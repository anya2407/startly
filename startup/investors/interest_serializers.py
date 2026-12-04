from decimal import Decimal

from rest_framework import serializers

from fundraising.serializers import calculate_equity_dilution_percentage

from .models import InvestmentInterestHistory, InvestmentInterestRequest


class InvestmentInterestHistorySerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = InvestmentInterestHistory
        fields = ["status", "status_label", "note", "changed_at"]
        read_only_fields = fields


class InvestmentInterestSubmissionSerializer(serializers.Serializer):
    investment_amount = serializers.DecimalField(
        max_digits=16,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    investment_type = serializers.ChoiceField(
        choices=InvestmentInterestRequest.INVESTMENT_TYPES
    )
    message = serializers.CharField(
        max_length=2000,
        trim_whitespace=True,
    )


class InvestmentInterestActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(
        choices=("ACCEPT", "REJECT", "REQUEST_INFO")
    )
    note = serializers.CharField(
        max_length=2000,
        allow_blank=True,
        required=False,
        trim_whitespace=True,
    )


class InvestmentInterestReplySerializer(serializers.Serializer):
    message = serializers.CharField(max_length=2000, trim_whitespace=True)


class InvestmentInterestRequestInvestorSerializer(serializers.ModelSerializer):
    startup_name = serializers.CharField(
        source="funding_requirement.fundraising_profile.startup.name",
        read_only=True,
    )
    profile_slug = serializers.CharField(
        source="funding_requirement.fundraising_profile.profile_slug",
        read_only=True,
    )
    funding_stage_label = serializers.CharField(
        source="funding_requirement.get_funding_stage_display",
        read_only=True,
    )
    investment_type_label = serializers.CharField(
        source="get_investment_type_display",
        read_only=True,
    )
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    status_history = InvestmentInterestHistorySerializer(many=True, read_only=True)

    class Meta:
        model = InvestmentInterestRequest
        fields = [
            "id",
            "startup_name",
            "profile_slug",
            "funding_stage_label",
            "investment_amount",
            "currency",
            "investment_type",
            "investment_type_label",
            "message",
            "status",
            "status_label",
            "created_at",
            "updated_at",
            "status_history",
        ]
        read_only_fields = fields


class InvestmentInterestRequestStartupSerializer(serializers.ModelSerializer):
    investor_name = serializers.SerializerMethodField()
    investor_email = serializers.EmailField(source="investor.user.email", read_only=True)
    funding_stage_label = serializers.CharField(
        source="funding_requirement.get_funding_stage_display",
        read_only=True,
    )
    investment_type_label = serializers.CharField(
        source="get_investment_type_display",
        read_only=True,
    )
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    estimated_equity_dilution_percentage = serializers.SerializerMethodField()
    status_history = InvestmentInterestHistorySerializer(many=True, read_only=True)

    class Meta:
        model = InvestmentInterestRequest
        fields = [
            "id",
            "investor_name",
            "investor_email",
            "funding_requirement_id",
            "funding_stage_label",
            "investment_amount",
            "currency",
            "investment_type",
            "investment_type_label",
            "message",
            "status",
            "status_label",
            "estimated_equity_dilution_percentage",
            "created_at",
            "updated_at",
            "status_history",
        ]
        read_only_fields = fields

    def get_investor_name(self, obj):
        return obj.investor.organization_name or obj.investor.full_name

    def get_estimated_equity_dilution_percentage(self, obj):
        if obj.investment_type != "EQUITY":
            return None
        requirement = obj.funding_requirement
        return calculate_equity_dilution_percentage(
            obj.investment_amount,
            requirement.current_valuation,
        )
