from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from activity.services import create_notification
from fundraising.models import FundraisingProfile, FundingRequirement
from startups.models import Startup

from .interest_serializers import (
    InvestmentInterestActionSerializer,
    InvestmentInterestReplySerializer,
    InvestmentInterestRequestInvestorSerializer,
    InvestmentInterestRequestStartupSerializer,
    InvestmentInterestSubmissionSerializer,
)
from .models import InvestmentInterestHistory, InvestmentInterestRequest
from .views import InvestorAPIView


def notify_interest_parties(interest_request, history):
    startup = interest_request.funding_requirement.fundraising_profile.startup
    investor_name = (
        interest_request.investor.organization_name
        or interest_request.investor.full_name
    )
    startup_url = "/startup/investor-requests/"
    investor_url = "/investor-dashboard/#investment-interest-requests"
    event_key = f"investment-interest:{interest_request.pk}:history:{history.pk}"

    if history.status == "PENDING" and history.note == "Interest request submitted.":
        investor_title = "Interest request submitted"
        investor_message = (
            f"Your interest in {startup.name} was submitted."
        )
        startup_title = "New investor interest"
        startup_message = (
            f"{investor_name} expressed interest in your "
            f"{interest_request.funding_requirement.get_funding_stage_display()} "
            "funding opportunity."
        )
    elif history.status == "PENDING":
        investor_title = "Information response sent"
        investor_message = (
            f"Your additional information for {startup.name} was sent to the founder."
        )
        startup_title = "Investor provided more information"
        startup_message = (
            f"{investor_name} replied to your information request for {startup.name}."
        )
    else:
        status_label = interest_request.get_status_display()
        investor_title = f"Investor request {status_label.lower()}"
        investor_message = (
            f"Your interest request for {startup.name} is now "
            f"{status_label.lower()}."
        )
        if history.note:
            investor_message = f"{investor_message} Founder message: {history.note}"
        startup_title = f"Investor request {status_label.lower()}"
        startup_message = (
            f"The request from {investor_name} for {startup.name} "
            f"is now {status_label.lower()}."
        )

    create_notification(
        recipient=interest_request.investor.user,
        title=investor_title,
        message=investor_message,
        category="FUNDING",
        url=investor_url,
        event_key=f"{event_key}:investor",
    )
    create_notification(
        recipient=startup.owner,
        title=startup_title,
        message=startup_message,
        category="FUNDING",
        url=startup_url,
        event_key=f"{event_key}:startup",
    )


class InvestmentInterestSubmissionView(InvestorAPIView):
    @transaction.atomic
    def post(self, request, profile_slug, requirement_id):
        investor, error = self.get_investor(request)
        if error:
            return error

        profile = get_object_or_404(
            FundraisingProfile,
            profile_slug=profile_slug,
            status="PUBLISHED",
        )
        if profile.section_visibility.get("funding") not in {"PUBLIC", "RESTRICTED"}:
            return Response(
                {"detail": "This startup is not accepting funding interest."},
                status=status.HTTP_404_NOT_FOUND,
            )
        requirement = get_object_or_404(
            FundingRequirement,
            pk=requirement_id,
            fundraising_profile=profile,
            is_draft=False,
        )

        serializer = InvestmentInterestSubmissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        interest_request, created = InvestmentInterestRequest.objects.get_or_create(
            investor=investor,
            funding_requirement=requirement,
            defaults={
                **serializer.validated_data,
                "currency": requirement.currency,
            },
        )
        if not created:
            return Response(
                {"detail": "You have already expressed interest in this opportunity."},
                status=status.HTTP_409_CONFLICT,
            )

        history = InvestmentInterestHistory.objects.create(
            interest_request=interest_request,
            status="PENDING",
            changed_by=request.user,
            note="Interest request submitted.",
        )
        notify_interest_parties(interest_request, history)
        return Response(
            InvestmentInterestRequestInvestorSerializer(
                interest_request,
                context={"request": request},
            ).data,
            status=status.HTTP_201_CREATED,
        )


class MyInvestmentInterestRequestsView(InvestorAPIView):
    def get(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        requests = InvestmentInterestRequest.objects.filter(
            investor=investor,
        ).select_related(
            "funding_requirement__fundraising_profile__startup",
        ).prefetch_related("status_history")
        return Response(
            InvestmentInterestRequestInvestorSerializer(
                requests,
                many=True,
                context={"request": request},
            ).data
        )


class MyInvestmentInterestRequestDetailView(InvestorAPIView):
    @transaction.atomic
    def patch(self, request, request_id):
        investor, error = self.get_investor(request)
        if error:
            return error
        interest_request = get_object_or_404(
            InvestmentInterestRequest.objects.select_for_update().select_related(
                "investor__user",
                "funding_requirement__fundraising_profile__startup",
            ).prefetch_related("status_history"),
            pk=request_id,
            investor=investor,
        )
        if interest_request.status != "MORE_INFO_REQUESTED":
            return Response(
                {"detail": "The founder has not requested more information."},
                status=status.HTTP_409_CONFLICT,
            )

        serializer = InvestmentInterestReplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = serializer.validated_data["message"]
        interest_request.status = "PENDING"
        interest_request.save(update_fields=["status", "updated_at"])
        history = InvestmentInterestHistory.objects.create(
            interest_request=interest_request,
            status="PENDING",
            changed_by=request.user,
            note=f"Investor response: {message}",
        )
        notify_interest_parties(interest_request, history)
        return Response(
            InvestmentInterestRequestInvestorSerializer(
                interest_request,
                context={"request": request},
            ).data
        )


class StartupInvestmentInterestRequestsView(APIView):
    permission_classes = [IsAuthenticated]

    def get_startup(self, request):
        try:
            return Startup.objects.get(owner=request.user)
        except Startup.DoesNotExist:
            return None

    def get(self, request):
        startup = self.get_startup(request)
        if startup is None:
            return Response(
                {"detail": "A startup account is required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        requests = InvestmentInterestRequest.objects.filter(
            funding_requirement__fundraising_profile__startup=startup,
        ).select_related(
            "investor__user",
            "funding_requirement__fundraising_profile__startup",
        ).prefetch_related("status_history")
        return Response(
            InvestmentInterestRequestStartupSerializer(
                requests,
                many=True,
                context={"request": request},
            ).data
        )


class StartupInvestmentInterestRequestDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def patch(self, request, request_id):
        interest_request = get_object_or_404(
            InvestmentInterestRequest.objects.select_for_update().select_related(
                "investor__user",
                "funding_requirement__fundraising_profile__startup",
            ).prefetch_related("status_history"),
            pk=request_id,
            funding_requirement__fundraising_profile__startup__owner=request.user,
        )
        serializer = InvestmentInterestActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if interest_request.status in {"ACCEPTED", "REJECTED"}:
            return Response(
                {"detail": "This investor request has already been resolved."},
                status=status.HTTP_409_CONFLICT,
            )

        action = serializer.validated_data["action"]
        new_status = {
            "ACCEPT": "ACCEPTED",
            "REJECT": "REJECTED",
            "REQUEST_INFO": "MORE_INFO_REQUESTED",
        }[action]
        note = serializer.validated_data.get("note", "")
        interest_request.status = new_status
        interest_request.save(update_fields=["status", "updated_at"])
        history = InvestmentInterestHistory.objects.create(
            interest_request=interest_request,
            status=new_status,
            changed_by=request.user,
            note=note,
        )
        notify_interest_parties(interest_request, history)
        return Response(
            InvestmentInterestRequestStartupSerializer(
                interest_request,
                context={"request": request},
            ).data
        )
