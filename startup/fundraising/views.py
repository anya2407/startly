import mimetypes

from django.http import FileResponse, Http404
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from startups.models import Startup
from .models import (
    FundraisingProfile,
    FundraisingTeamMember,
    ProductShowcase,
    StartupAchievement,
    FundraisingDocument,
    FundingRequirement,
    FundingAllocation,
    FundingMilestone,
)
from .serializers import (
    FundraisingProfileSerializer,
    TeamMemberSerializer,
    ProductSerializer,
    AchievementSerializer,
    DocumentSerializer,
    FundingRequirementSerializer,
    FundingAllocationSerializer,
    FundingMilestoneSerializer,
    ProfileVisibilitySerializer,
)


def get_owned_startup(request):
    try:
        return Startup.objects.get(owner=request.user)
    except Startup.DoesNotExist:
        raise Http404("Startup profile not found")


def get_owned_profile(request):
    startup = get_owned_startup(request)
    try:
        return FundraisingProfile.objects.get(startup=startup)
    except FundraisingProfile.DoesNotExist:
        raise Http404("Fundraising profile not found")


def prepare_profile_for_edit(profile):
    if profile.status not in {"DRAFT", "PUBLISHED", "UNPUBLISHED"}:
        profile.status = "DRAFT"
        profile.save(update_fields=["status", "updated_at"])


def profile_readiness(profile):
    startup = profile.startup
    overview_complete = bool(
        startup.name.strip()
        and startup.industry.strip()
        and (profile.description.strip() or startup.description.strip())
        and profile.stage
    )
    sections = [
        {"key": "startup_overview", "label": "Basic startup information", "complete": overview_complete, "url": "/fundraising-profile/#basic-info"},
    ]
    complete_count = sum(section["complete"] for section in sections)
    return {
        "percentage": round(complete_count * 100 / len(sections)),
        "ready": complete_count == len(sections),
        "sections": sections,
        "missing": [section["label"] for section in sections if not section["complete"]],
        "status": profile.status,
        "profile_slug": profile.profile_slug,
        "public_url": f"/fundraising/{profile.profile_slug}/" if profile.profile_slug else None,
    }


def owner_profile_preview(profile, request=None):
    request_context = {"request": request} if request else {}
    return {
        "profile": FundraisingProfileSerializer(
            profile, context=request_context
        ).data,
        "startup": {
            "name": profile.startup.name,
            "industry": profile.startup.industry,
            "website": profile.startup.website,
            "location": profile.startup.location,
        },
        "funding_requirements": FundingRequirementSerializer(
            profile.funding_requirements.order_by("-updated_at", "-id"),
            many=True,
            context=request_context,
        ).data,
    }


class FundraisingProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_owned_profile(request)
        return Response(FundraisingProfileSerializer(profile, context={"request": request}).data)

    def post(self, request):
        startup = get_owned_startup(request)
        if hasattr(startup, "fundraising_profile"):
            return Response(
                {"error": "This startup already has a fundraising profile."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = FundraisingProfileSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        profile = serializer.save(startup=startup)
        return Response(
            FundraisingProfileSerializer(profile, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    def put(self, request):
        return self._update(request)

    def patch(self, request):
        return self._update(request)

    @transaction.atomic
    def _update(self, request):
        profile = get_owned_profile(request)
        serializer = FundraisingProfileSerializer(
            profile,
            data=request.data,
            partial=request.method == "PATCH",
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        prepare_profile_for_edit(profile)
        serializer.save()
        return Response(serializer.data)


class RelatedListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    model = None
    serializer_class = None

    def get_profile(self, request):
        return get_owned_profile(request)

    def get(self, request):
        profile = self.get_profile(request)
        queryset = self.model.objects.filter(profile=profile)
        serializer = self.serializer_class(
            queryset,
            many=True,
            context={"request": request},
        )
        return Response(serializer.data)

    @transaction.atomic
    def post(self, request):
        profile = self.get_profile(request)
        serializer = self.serializer_class(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        prepare_profile_for_edit(profile)
        serializer.save(profile=profile)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class RelatedDetailView(APIView):
    permission_classes = [IsAuthenticated]
    model = None
    serializer_class = None

    def get_object(self, request, pk):
        profile = get_owned_profile(request)
        try:
            return self.model.objects.get(pk=pk, profile=profile)
        except self.model.DoesNotExist:
            raise Http404

    def get(self, request, pk):
        obj = self.get_object(request, pk)
        return Response(
            self.serializer_class(obj, context={"request": request}).data
        )

    def put(self, request, pk):
        return self._update(request, pk, False)

    def patch(self, request, pk):
        return self._update(request, pk, True)

    @transaction.atomic
    def _update(self, request, pk, partial):
        obj = self.get_object(request, pk)
        serializer = self.serializer_class(
            obj,
            data=request.data,
            partial=partial,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        prepare_profile_for_edit(obj.profile)
        serializer.save()
        return Response(serializer.data)

    @transaction.atomic
    def delete(self, request, pk):
        obj = self.get_object(request, pk)
        prepare_profile_for_edit(obj.profile)
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeamListCreateView(RelatedListCreateView):
    model = FundraisingTeamMember
    serializer_class = TeamMemberSerializer


class TeamDetailView(RelatedDetailView):
    model = FundraisingTeamMember
    serializer_class = TeamMemberSerializer


class ProductListCreateView(RelatedListCreateView):
    model = ProductShowcase
    serializer_class = ProductSerializer


class ProductDetailView(RelatedDetailView):
    model = ProductShowcase
    serializer_class = ProductSerializer


class AchievementListCreateView(RelatedListCreateView):
    model = StartupAchievement
    serializer_class = AchievementSerializer


class AchievementDetailView(RelatedDetailView):
    model = StartupAchievement
    serializer_class = AchievementSerializer


class DocumentListCreateView(RelatedListCreateView):
    model = FundraisingDocument
    serializer_class = DocumentSerializer


class DocumentDetailView(RelatedDetailView):
    model = FundraisingDocument
    serializer_class = DocumentSerializer


class DocumentDownloadView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        try:
            document = FundraisingDocument.objects.select_related("profile__startup").get(
                pk=pk
            )
        except FundraisingDocument.DoesNotExist:
            raise Http404

        user = request.user
        is_owner = user.is_authenticated and (
            document.profile.startup.owner_id == user.id
        )
        is_admin = user.is_authenticated and user.is_staff
        public_access = (
            document.visibility == "PUBLIC"
            and document.profile.status == "PUBLISHED"
        )
        restricted_access = (
            document.visibility == "RESTRICTED"
            and document.profile.status == "PUBLISHED"
            and user.is_authenticated
        )
        if not (public_access or restricted_access or is_owner or is_admin):
            raise Http404
        if not document.file:
            raise Http404

        content_type = mimetypes.guess_type(document.file.name)[0] or "application/octet-stream"
        return FileResponse(document.file.open("rb"), content_type=content_type)


def get_owned_requirement(request, requirement_id, for_update=False):
    queryset = FundingRequirement.objects.select_related(
        "fundraising_profile__startup"
    )
    if for_update:
        queryset = queryset.select_for_update()
    try:
        return queryset.get(
            pk=requirement_id,
            fundraising_profile__startup__owner=request.user,
        )
    except FundingRequirement.DoesNotExist:
        raise Http404("Funding requirement not found")


class FundingRequirementListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get_queryset(self, request):
        try:
            profile = FundraisingProfile.objects.get(startup__owner=request.user)
        except FundraisingProfile.DoesNotExist:
            raise Http404("Fundraising profile not found")
        return FundingRequirement.objects.filter(
            fundraising_profile=profile
        ).prefetch_related("allocations", "milestones")

    def get(self, request):
        requirements = self.get_queryset(request)
        return Response(
            FundingRequirementSerializer(requirements, many=True).data
        )

    @transaction.atomic
    def post(self, request):
        try:
            profile = FundraisingProfile.objects.get(startup__owner=request.user)
        except FundraisingProfile.DoesNotExist:
            raise Http404("Fundraising profile not found")
        serializer = FundingRequirementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        prepare_profile_for_edit(profile)
        requirement = serializer.save(fundraising_profile=profile)
        return Response(
            FundingRequirementSerializer(requirement).data,
            status=status.HTTP_201_CREATED,
        )


class FundingRequirementDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, requirement_id):
        requirement = get_owned_requirement(request, requirement_id)
        return Response(FundingRequirementSerializer(requirement).data)

    def put(self, request, requirement_id):
        return self._update(request, requirement_id, partial=False)

    def patch(self, request, requirement_id):
        return self._update(request, requirement_id, partial=True)

    @transaction.atomic
    def _update(self, request, requirement_id, partial):
        requirement = get_owned_requirement(request, requirement_id, for_update=True)
        serializer = FundingRequirementSerializer(
            requirement, data=request.data, partial=partial
        )
        serializer.is_valid(raise_exception=True)
        prepare_profile_for_edit(requirement.fundraising_profile)
        requirement = serializer.save()
        return Response(FundingRequirementSerializer(requirement).data)

    @transaction.atomic
    def delete(self, request, requirement_id):
        requirement = get_owned_requirement(request, requirement_id, for_update=True)
        prepare_profile_for_edit(requirement.fundraising_profile)
        requirement.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FundingAllocationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, requirement_id):
        requirement = get_owned_requirement(request, requirement_id)
        serializer = FundingAllocationSerializer(
            requirement.allocations.all(),
            many=True,
            context={"funding_requirement": requirement},
        )
        return Response(serializer.data)

    @transaction.atomic
    def post(self, request, requirement_id):
        requirement = get_owned_requirement(request, requirement_id, for_update=True)
        serializer = FundingAllocationSerializer(
            data=request.data,
            context={"funding_requirement": requirement},
        )
        serializer.is_valid(raise_exception=True)
        prepare_profile_for_edit(requirement.fundraising_profile)
        allocation = serializer.save(funding_requirement=requirement)
        return Response(
            FundingAllocationSerializer(
                allocation,
                context={"funding_requirement": requirement},
            ).data,
            status=status.HTTP_201_CREATED,
        )


class FundingAllocationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, requirement_id, allocation_id):
        requirement = get_owned_requirement(
            request,
            requirement_id,
            for_update=transaction.get_connection().in_atomic_block,
        )
        try:
            allocation = requirement.allocations.get(pk=allocation_id)
        except FundingAllocation.DoesNotExist:
            raise Http404("Funding allocation not found")
        return requirement, allocation

    def get(self, request, requirement_id, allocation_id):
        requirement, allocation = self.get_object(
            request, requirement_id, allocation_id
        )
        return Response(FundingAllocationSerializer(
            allocation, context={"funding_requirement": requirement}
        ).data)

    @transaction.atomic
    def put(self, request, requirement_id, allocation_id):
        return self._update(request, requirement_id, allocation_id, False)

    @transaction.atomic
    def patch(self, request, requirement_id, allocation_id):
        return self._update(request, requirement_id, allocation_id, True)

    def _update(self, request, requirement_id, allocation_id, partial):
        requirement, allocation = self.get_object(
            request, requirement_id, allocation_id
        )
        serializer = FundingAllocationSerializer(
            allocation,
            data=request.data,
            partial=partial,
            context={"funding_requirement": requirement},
        )
        serializer.is_valid(raise_exception=True)
        prepare_profile_for_edit(requirement.fundraising_profile)
        allocation = serializer.save()
        return Response(FundingAllocationSerializer(
            allocation, context={"funding_requirement": requirement}
        ).data)

    @transaction.atomic
    def delete(self, request, requirement_id, allocation_id):
        requirement, allocation = self.get_object(request, requirement_id, allocation_id)
        prepare_profile_for_edit(requirement.fundraising_profile)
        if requirement.allocation_complete:
            requirement.allocation_complete = False
            requirement.save(update_fields=["allocation_complete", "updated_at"])
        allocation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FundingMilestoneListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, requirement_id):
        requirement = get_owned_requirement(request, requirement_id)
        return Response(
            FundingMilestoneSerializer(requirement.milestones.all(), many=True).data
        )

    @transaction.atomic
    def post(self, request, requirement_id):
        requirement = get_owned_requirement(request, requirement_id)
        serializer = FundingMilestoneSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        prepare_profile_for_edit(requirement.fundraising_profile)
        milestone = serializer.save(funding_requirement=requirement)
        return Response(
            FundingMilestoneSerializer(milestone).data,
            status=status.HTTP_201_CREATED,
        )


class FundingMilestoneDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, request, requirement_id, milestone_id):
        requirement = get_owned_requirement(
            request,
            requirement_id,
            for_update=transaction.get_connection().in_atomic_block,
        )
        try:
            return requirement.milestones.get(pk=milestone_id)
        except FundingMilestone.DoesNotExist:
            raise Http404("Funding milestone not found")

    def get(self, request, requirement_id, milestone_id):
        milestone = self.get_object(request, requirement_id, milestone_id)
        return Response(FundingMilestoneSerializer(milestone).data)

    def put(self, request, requirement_id, milestone_id):
        return self._update(request, requirement_id, milestone_id, False)

    def patch(self, request, requirement_id, milestone_id):
        return self._update(request, requirement_id, milestone_id, True)

    @transaction.atomic
    def _update(self, request, requirement_id, milestone_id, partial):
        milestone = self.get_object(request, requirement_id, milestone_id)
        serializer = FundingMilestoneSerializer(
            milestone, data=request.data, partial=partial
        )
        serializer.is_valid(raise_exception=True)
        prepare_profile_for_edit(milestone.funding_requirement.fundraising_profile)
        return Response(FundingMilestoneSerializer(serializer.save()).data)

    @transaction.atomic
    def delete(self, request, requirement_id, milestone_id):
        milestone = self.get_object(request, requirement_id, milestone_id)
        prepare_profile_for_edit(milestone.funding_requirement.fundraising_profile)
        milestone.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProfileReadinessView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(profile_readiness(get_owned_profile(request)))


class ProfilePreviewView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_owned_profile(request)
        return Response(owner_profile_preview(profile, request))


class ProfileVisibilityView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_owned_profile(request)
        return Response({"section_visibility": profile.section_visibility})

    def patch(self, request):
        with transaction.atomic():
            profile = get_owned_profile(request)
            serializer = ProfileVisibilitySerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            prepare_profile_for_edit(profile)
            settings_to_update = dict(profile.section_visibility)
            settings_to_update.update(serializer.validated_data["section_visibility"])
            profile.section_visibility = settings_to_update
            profile.save(update_fields=["section_visibility", "updated_at"])
            return Response({"section_visibility": profile.section_visibility})


class ProfileSaveDraftView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        profile = get_owned_profile(request)
        prepare_profile_for_edit(profile)
        profile.status = "DRAFT"
        profile.save(update_fields=["status", "updated_at"])
        return Response(profile_readiness(profile))


class ProfilePublishView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        profile = get_owned_profile(request)
        if profile.status not in ("DRAFT", "UNPUBLISHED", "PUBLISHED"):
            return Response(
                {"error": "This profile cannot be published from its current status."},
                status=status.HTTP_409_CONFLICT,
            )
        readiness = profile_readiness(profile)
        if not readiness["ready"]:
            return Response(
                {"error": "The profile is incomplete.", "readiness": readiness},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not profile.profile_slug:
            base_slug = slugify(profile.startup.name) or "startup"
            profile.profile_slug = f"{base_slug}-{profile.pk}"
        profile.status = "PUBLISHED"
        profile.published_at = timezone.now()
        profile.save(
            update_fields=["status", "profile_slug", "published_at", "updated_at"]
        )
        return Response(profile_readiness(profile))


class ProfileUnpublishView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        profile = get_owned_profile(request)
        if profile.status != "PUBLISHED":
            return Response(
                {"error": "Only a published profile can be unpublished."},
                status=status.HTTP_409_CONFLICT,
            )
        profile.status = "UNPUBLISHED"
        profile.save(update_fields=["status", "updated_at"])
        return Response(profile_readiness(profile))


class PublicFundraisingProfileView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, profile_slug):
        try:
            profile = FundraisingProfile.objects.select_related(
                "startup"
            ).prefetch_related(
                "team_members", "products", "achievements", "documents",
                "funding_requirements__allocations",
                "funding_requirements__milestones",
            ).get(profile_slug=profile_slug, status="PUBLISHED")
        except FundraisingProfile.DoesNotExist:
            raise Http404("Published fundraising profile not found")

        visibility = profile.section_visibility
        full = owner_profile_preview(profile, request)
        profile_data = full["profile"]
        user_is_authenticated = request.user.is_authenticated

        def section_is_visible(section):
            level = visibility.get(section, "PRIVATE")
            return level == "PUBLIC" or (
                level == "RESTRICTED" and user_is_authenticated
            )

        result = {
            "slug": profile.profile_slug,
            "published_at": profile.published_at,
        }
        if section_is_visible("startup_overview"):
            result["startup"] = full["startup"]
            result["overview"] = {
                key: profile_data.get(key)
                for key in (
                    "logo", "tagline", "city", "state", "country",
                    "business_models", "founding_year", "stage", "description",
                )
            }
        if section_is_visible("problem_solution"):
            result["problem_solution"] = {
                key: profile_data.get(key)
                for key in (
                    "problem_statement", "proposed_solution", "target_audience",
                    "usp",
                )
            }
        if section_is_visible("products"):
            result["products"] = profile_data["products"]
        if section_is_visible("team"):
            result["team_members"] = [
                member for member in profile_data["team_members"]
                if member["public_consent"]
            ]
        if section_is_visible("traction"):
            result["achievements"] = profile_data["achievements"]
        if section_is_visible("documents"):
            investor_profile = getattr(request.user, "investor_profile", None)
            public_documents_only = investor_profile is not None
            result["documents"] = [
                document
                for document in profile_data["documents"]
                if document["visibility"] == "PUBLIC"
                or (
                    not public_documents_only
                    and document["visibility"] == "RESTRICTED"
                    and user_is_authenticated
                )
            ]
        if section_is_visible("funding"):
            funding = [
                item for item in full["funding_requirements"] if not item["is_draft"]
            ]
            for item in funding:
                if not section_is_visible("allocations"):
                    item.pop("allocations", None)
                if not section_is_visible("milestones"):
                    item.pop("milestones", None)
            result["funding_requirements"] = funding
        return Response(result)


