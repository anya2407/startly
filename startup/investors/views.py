from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    InvestmentApproach,
    InvestmentCapacity,
    InvestmentPreferences,
    InvestorPortfolioEntry,
    InvestorProfile,
)
from .serializers import (
    InvestmentApproachSerializer,
    InvestmentCapacitySerializer,
    InvestmentPreferencesSerializer,
    InvestorPortfolioSerializer,
    InvestorProfileSerializer,
    PublicInvestorProfileSerializer,
)


class InvestorAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get_investor(self, request):
        try:
            investor = InvestorProfile.objects.select_related("user").get(
                user=request.user
            )
        except InvestorProfile.DoesNotExist:
            return None, Response(
                {"detail": "An investor account is required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if investor.account_status == "SUSPENDED":
            return None, Response(
                {"detail": "This investor account is suspended."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return investor, None


class InvestorProfileView(InvestorAPIView):
    def get(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        return Response(InvestorProfileSerializer(investor).data)

    def patch(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        serializer = InvestorProfileSerializer(
            investor, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PublicInvestorProfileView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, public_id):
        investor = get_object_or_404(
            InvestorProfile.objects.select_related("capacity", "preferences", "approach"),
            public_id=public_id,
            visibility="PUBLIC",
            account_status="ACTIVE",
        )
        return Response(PublicInvestorProfileSerializer(investor).data)


class InvestorPreferencesView(InvestorAPIView):
    def get(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        preferences, _ = InvestmentPreferences.objects.get_or_create(investor=investor)
        return Response(InvestmentPreferencesSerializer(preferences).data)

    def patch(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        preferences, _ = InvestmentPreferences.objects.get_or_create(investor=investor)
        serializer = InvestmentPreferencesSerializer(
            preferences, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class InvestorCapacityView(InvestorAPIView):
    def get(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        capacity, _ = InvestmentCapacity.objects.get_or_create(investor=investor)
        return Response(InvestmentCapacitySerializer(capacity).data)

    def patch(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        capacity, _ = InvestmentCapacity.objects.get_or_create(investor=investor)
        serializer = InvestmentCapacitySerializer(
            capacity, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class InvestorPortfolioView(InvestorAPIView):
    def get(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        entries = investor.portfolio.all()
        return Response(InvestorPortfolioSerializer(entries, many=True).data)

    def post(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        serializer = InvestorPortfolioSerializer(data=request.data)
        if serializer.is_valid():
            entry = serializer.save(investor=investor)
            return Response(
                InvestorPortfolioSerializer(entry).data,
                status=status.HTTP_201_CREATED,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class InvestorPortfolioDetailView(InvestorAPIView):
    def get_entry(self, investor, entry_id):
        return get_object_or_404(
            InvestorPortfolioEntry, pk=entry_id, investor=investor
        )

    def patch(self, request, entry_id):
        investor, error = self.get_investor(request)
        if error:
            return error
        entry = self.get_entry(investor, entry_id)
        serializer = InvestorPortfolioSerializer(
            entry, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, entry_id):
        investor, error = self.get_investor(request)
        if error:
            return error
        self.get_entry(investor, entry_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvestorApproachView(InvestorAPIView):
    def get(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        approach, _ = InvestmentApproach.objects.get_or_create(investor=investor)
        return Response(InvestmentApproachSerializer(approach).data)

    def patch(self, request):
        investor, error = self.get_investor(request)
        if error:
            return error
        approach, _ = InvestmentApproach.objects.get_or_create(investor=investor)
        serializer = InvestmentApproachSerializer(
            approach, data=request.data, partial=True
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


