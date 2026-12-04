from decimal import Decimal, ROUND_HALF_UP

from rest_framework import serializers
from django.db.models import Sum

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


class TeamMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = FundraisingTeamMember
        fields = ["id", "full_name", "designation", "profile_picture", "skills",
                  "previous_experience", "linkedin_url", "public_consent"]
        read_only_fields = ["id"]


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductShowcase
        fields = ["id", "product_name", "description", "development_stage",
                  "technologies_used", "product_url", "screenshots", "demo_video_url"]
        read_only_fields = ["id"]


class AchievementSerializer(serializers.ModelSerializer):
    class Meta:
        model = StartupAchievement
        fields = ["id", "customers_users", "paying_customers", "monthly_active_users", "revenue",
                  "monthly_growth_rate", "downloads", "partnerships", "awards",
                  "previous_achievements", "previous_funding"]
        read_only_fields = ["id"]


class DocumentSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()
    file = serializers.FileField(write_only=True)

    class Meta:
        model = FundraisingDocument
        fields = ["id", "title", "document_type", "file", "file_url",
                  "visibility", "uploaded_at"]
        read_only_fields = ["id", "uploaded_at", "file_url"]

    def validate(self, attrs):
        if not self.instance and "visibility" not in self.initial_data:
            restricted_types = {
                "PITCH_DECK", "BUSINESS_PLAN", "FINANCIAL_PROJECTIONS"
            }
            attrs["visibility"] = (
                "RESTRICTED"
                if attrs.get("document_type") in restricted_types
                else "PRIVATE"
            )
        return attrs

    def get_file_url(self, obj):
        request = self.context.get("request")
        if not obj.file:
            return None
        return (
            request.build_absolute_uri(
                f"/api/fundraising/documents/{obj.id}/download/"
            )
            if request else f"/api/fundraising/documents/{obj.id}/download/"
        )


class FundraisingProfileSerializer(serializers.ModelSerializer):
    team_members = TeamMemberSerializer(many=True, read_only=True)
    products = ProductSerializer(many=True, read_only=True)
    achievements = AchievementSerializer(many=True, read_only=True)
    documents = DocumentSerializer(many=True, read_only=True)
    startup_name = serializers.CharField(source="startup.name", read_only=True)
    startup_website = serializers.URLField(source="startup.website", read_only=True)
    startup_industry = serializers.CharField(source="startup.industry", read_only=True)

    class Meta:
        model = FundraisingProfile
        fields = ["id", "startup", "startup_name", "startup_website",
                  "startup_industry", "tagline", "logo", "city", "state", "country",
                  "business_models",
                  "founding_year", "stage", "description", "problem_statement",
                  "proposed_solution", "target_audience", "usp",
                  "status", "team_members", "products", "achievements", "documents",
                  "profile_slug", "section_visibility", "published_at",
                  "created_at", "updated_at"]
        read_only_fields = [
            "id", "startup", "status", "profile_slug", "section_visibility",
            "published_at", "created_at", "updated_at",
        ]

    def validate_business_models(self, value):
        if not isinstance(value, list) or any(
            not isinstance(item, str) or not item.strip() for item in value
        ):
            raise serializers.ValidationError(
                "Provide a list of non-empty business model names."
            )
        if len(value) > 20:
            raise serializers.ValidationError(
                "No more than 20 business models are allowed."
            )
        return value


class FundingAllocationSerializer(serializers.ModelSerializer):
    percentage = serializers.DecimalField(
        max_digits=6, decimal_places=2, read_only=True
    )

    class Meta:
        model = FundingAllocation
        fields = [
            "id", "category", "custom_category", "amount", "percentage",
            "description", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Allocation amount must be positive.")
        requirement = self.context["funding_requirement"]
        if requirement.funding_amount is None:
            raise serializers.ValidationError(
                "Set a funding amount before creating allocations."
            )
        current_total = requirement.allocations.exclude(
            pk=self.instance.pk if self.instance else None
        ).aggregate(total=Sum("amount"))["total"] or 0
        if current_total + value > requirement.funding_amount:
            raise serializers.ValidationError(
                "Total allocations cannot exceed the funding amount."
            )
        if requirement.allocation_complete and current_total + value != requirement.funding_amount:
            raise serializers.ValidationError(
                "Completed allocations must equal the funding amount."
            )
        return value

    def validate(self, attrs):
        category = attrs.get(
            "category",
            self.instance.category if self.instance else None,
        )
        custom_category = attrs.get(
            "custom_category",
            self.instance.custom_category if self.instance else "",
        )
        if category == "OTHER" and not custom_category.strip():
            raise serializers.ValidationError(
                {"custom_category": "Provide a category name for Other."}
            )
        return attrs


class FundingMilestoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = FundingMilestone
        fields = [
            "id", "title", "description", "expected_completion_date",
            "estimated_budget", "expected_outcome", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class FundingRequirementSerializer(serializers.ModelSerializer):
    allocations = FundingAllocationSerializer(many=True, read_only=True)
    milestones = FundingMilestoneSerializer(many=True, read_only=True)
    funding_stage_label = serializers.CharField(
        source="get_funding_stage_display", read_only=True
    )
    funding_type_label = serializers.CharField(
        source="get_funding_type_display", read_only=True
    )
    fundraising_status_label = serializers.CharField(
        source="get_fundraising_status_display", read_only=True
    )
    allocated_total = serializers.SerializerMethodField()
    unallocated_amount = serializers.SerializerMethodField()
    estimated_equity_dilution_percentage = serializers.SerializerMethodField()

    class Meta:
        model = FundingRequirement
        fields = [
            "id", "funding_stage", "funding_stage_label", "funding_amount",
            "currency", "funding_type", "funding_type_label",
            "fundraising_status", "fundraising_status_label",
            "fundraising_deadline", "previous_funding_received",
            "current_valuation", "funding_purpose", "funding_description",
            "current_challenges", "expected_impact", "allocation_complete",
            "utilization_timeline", "expected_growth",
            "expected_customer_increase", "planned_hiring",
            "additional_information", "is_draft", "allocations", "milestones",
            "allocated_total", "unallocated_amount",
            "estimated_equity_dilution_percentage", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "funding_stage_label", "funding_type_label",
            "fundraising_status_label", "allocations", "milestones",
            "allocated_total", "unallocated_amount",
            "estimated_equity_dilution_percentage", "created_at", "updated_at",
        ]

    def get_allocated_total(self, obj):
        return obj.allocations.aggregate(total=Sum("amount"))["total"] or 0

    def get_unallocated_amount(self, obj):
        if obj.funding_amount is None:
            return None
        return obj.funding_amount - self.get_allocated_total(obj)

    def get_estimated_equity_dilution_percentage(self, obj):
        if obj.funding_type != "EQUITY":
            return None
        return calculate_equity_dilution_percentage(
            obj.funding_amount,
            obj.current_valuation,
        )

    def validate_funding_purpose(self, value):
        allowed = {choice[0] for choice in FundingRequirement.PURPOSE_CATEGORIES}
        if not isinstance(value, list) or any(item not in allowed for item in value):
            raise serializers.ValidationError("Choose valid funding purpose categories.")
        return value

    def validate_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isalpha():
            raise serializers.ValidationError("Currency must be a three-letter code.")
        return value

    def validate(self, attrs):
        amount = attrs.get(
            "funding_amount",
            self.instance.funding_amount if self.instance else None,
        )
        is_draft = attrs.get(
            "is_draft",
            self.instance.is_draft if self.instance else True,
        )
        allocation_complete = attrs.get(
            "allocation_complete",
            self.instance.allocation_complete if self.instance else False,
        )
        if amount is not None and amount < 0:
            raise serializers.ValidationError(
                {"funding_amount": "Funding amount cannot be negative."}
            )
        if not is_draft and not amount:
            raise serializers.ValidationError(
                {"funding_amount": "Enter a funding amount before publishing."}
            )
        if not is_draft:
            for field in ("funding_stage", "funding_type", "fundraising_status"):
                value = attrs.get(
                    field,
                    getattr(self.instance, field, "") if self.instance else "",
                )
                if not value:
                    raise serializers.ValidationError(
                        {field: "This field is required to publish a requirement."}
                    )
        if self.instance:
            allocated = self.instance.allocations.aggregate(
                total=Sum("amount")
            )["total"] or 0
            if amount is not None and allocated > amount:
                raise serializers.ValidationError(
                    {"funding_amount": "Funding amount cannot be less than allocations."}
                )
            if allocation_complete and (
                amount is None or allocated != amount
            ):
                raise serializers.ValidationError(
                    {"allocation_complete": "Allocations must equal the funding amount."}
                )
        return attrs


def calculate_equity_dilution_percentage(investment_amount, current_valuation):
    if (
        investment_amount is None
        or current_valuation is None
        or investment_amount <= 0
        or current_valuation <= 0
    ):
        return None

    post_money_valuation = current_valuation + investment_amount
    percentage = investment_amount * Decimal("100") / post_money_valuation
    return percentage.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class ProfileVisibilitySerializer(serializers.Serializer):
    section_visibility = serializers.DictField(
        child=serializers.ChoiceField(choices=FundraisingProfile.VISIBILITY_LEVELS)
    )

    def validate_section_visibility(self, value):
        unknown = set(value) - set(FundraisingProfile.VISIBILITY_SECTIONS)
        if unknown:
            raise serializers.ValidationError(
                f"Unknown section(s): {', '.join(sorted(unknown))}."
            )
        return value


