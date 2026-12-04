from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from activity.services import record_profile_view

from .discovery import (
    DiscoveryFilterSerializer,
    DiscoveryPagination,
    apply_discovery_filters,
    order_discovery_queryset,
    visible_discovery_profiles,
)
from .discovery_serializers import (
    DiscoveryStartupSerializer,
    InvestorShortlistItemSerializer,
    InvestorStartupVisitSerializer,
    ProfileSlugSerializer,
    ShortlistNoteSerializer,
)
from .models import InvestorShortlistItem, InvestorStartupVisit
from .recommendations import score_criteria
from .views import InvestorAPIView


MULTI_VALUE_FILTERS = ("industry", "stage")


def validated_discovery_filters(request):
    allowed = set(DiscoveryFilterSerializer().fields) | {"page", "page_size"}
    unknown = set(request.query_params) - allowed
    if unknown:
        raise ValidationError({
            "query": f"Unknown filter parameter(s): {', '.join(sorted(unknown))}."
        })
    query = {
        key: request.query_params.get(key)
        for key in request.query_params
        if key not in MULTI_VALUE_FILTERS
    }
    for key in MULTI_VALUE_FILTERS:
        values = request.query_params.getlist(key)
        values = [
            item.strip()
            for value in values
            for item in value.split(",")
            if item.strip()
        ]
        if values:
            query[key] = values
    serializer = DiscoveryFilterSerializer(data=query)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def discover_page(request, investor, queryset):
    filters = validated_discovery_filters(request)
    queryset = apply_discovery_filters(queryset, filters)
    queryset = order_discovery_queryset(queryset, filters["sort"])
    paginator = DiscoveryPagination()
    page = paginator.paginate_queryset(queryset, request)
    data = DiscoveryStartupSerializer(
        page, many=True, context={"investor": investor, "request": request}
    ).data
    return paginator.get_paginated_response(data)


def visible_profile_for_slug(investor, profile_slug):
    return get_object_or_404(
        visible_discovery_profiles(investor), profile_slug=profile_slug
    )


class StartupDiscoveryView(InvestorAPIView):
    def get(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        return discover_page(
            request, investor, visible_discovery_profiles(investor)
        )


class StartupRecommendationsView(InvestorAPIView):
    def get(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        queryset = visible_discovery_profiles(investor).filter(
            match_score__gt=0,
            strict_range_compatible=True,
        )
        return discover_page(request, investor, queryset)


class StartupMatchView(InvestorAPIView):
    def get(self, request, profile_slug):
        investor, error = self.get_investor(request)
        if error:
            return error
        profile = visible_profile_for_slug(investor, profile_slug)
        return Response({
            "startup": DiscoveryStartupSerializer(
                profile, context={"investor": investor, "request": request}
            ).data,
            "match": score_criteria(investor, profile),
        })


class InvestorShortlistView(InvestorAPIView):
    def get(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        visible_ids = visible_discovery_profiles(investor).values("pk")
        queryset = InvestorShortlistItem.objects.filter(
            investor=investor,
            fundraising_profile_id__in=visible_ids,
        ).prefetch_related(
            Prefetch(
                "fundraising_profile",
                queryset=visible_discovery_profiles(investor),
            )
        )
        paginator = DiscoveryPagination()
        page = paginator.paginate_queryset(queryset, request)
        serializer = InvestorShortlistItemSerializer(
            page,
            many=True,
            context={"investor": investor, "request": request},
        )
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        serializer = ProfileSlugSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = visible_profile_for_slug(
            investor, serializer.validated_data["profile_slug"]
        )
        item, created = InvestorShortlistItem.objects.get_or_create(
            investor=investor,
            fundraising_profile=profile,
        )
        profile.is_shortlisted = True
        profile.shortlist_id = item.pk
        profile.shortlist_note = item.private_note
        item.fundraising_profile = profile
        response = InvestorShortlistItemSerializer(
            item, context={"investor": investor, "request": request}
        )
        return Response(
            response.data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class InvestorShortlistDetailView(InvestorAPIView):
    def get_item(self, investor, item_id):
        return get_object_or_404(
            InvestorShortlistItem.objects.filter(
                investor=investor,
                fundraising_profile__status="PUBLISHED",
                fundraising_profile__section_visibility__startup_overview__in=(
                    "PUBLIC", "RESTRICTED"
                ),
            ).prefetch_related(
                Prefetch(
                    "fundraising_profile",
                    queryset=visible_discovery_profiles(investor),
                )
            ),
            pk=item_id,
        )

    def patch(self, request, item_id):
        investor, error = self.get_investor(request)
        if error:
            return error
        item = self.get_item(investor, item_id)
        serializer = ShortlistNoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item.private_note = serializer.validated_data["private_note"]
        item.save(update_fields=["private_note", "updated_at"])
        return Response(InvestorShortlistItemSerializer(
            item, context={"investor": investor, "request": request}
        ).data)

    def delete(self, request, item_id):
        investor, error = self.get_investor(request)
        if error:
            return error
        self.get_item(investor, item_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvestorStartupVisitsView(InvestorAPIView):
    def get(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        visible_ids = visible_discovery_profiles(investor).values("pk")
        queryset = InvestorStartupVisit.objects.filter(
            investor=investor,
            fundraising_profile_id__in=visible_ids,
        ).prefetch_related(
            Prefetch(
                "fundraising_profile",
                queryset=visible_discovery_profiles(investor),
            )
        ).order_by("-visited_at", "-id")
        paginator = DiscoveryPagination()
        page = paginator.paginate_queryset(queryset, request)
        serializer = InvestorStartupVisitSerializer(
            page,
            many=True,
            context={"investor": investor, "request": request},
        )
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        serializer = ProfileSlugSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = visible_profile_for_slug(
            investor, serializer.validated_data["profile_slug"]
        )
        visit, created = InvestorStartupVisit.objects.get_or_create(
            investor=investor,
            fundraising_profile=profile,
        )
        if not created:
            visit.visited_at = timezone.now()
            visit.save(update_fields=["visited_at"])
        record_profile_view(profile.startup, request.user)
        return Response(
            {"visited_at": visit.visited_at},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
