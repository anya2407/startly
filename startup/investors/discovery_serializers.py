from rest_framework import serializers

from fundraising.models import FundingRequirement
from .models import InvestorShortlistItem, InvestorStartupVisit
from .recommendations import score_criteria


class DiscoveryStartupSerializer(serializers.ModelSerializer):
    profile_slug = serializers.CharField(read_only=True)
    profile_completeness = serializers.FloatField(read_only=True)
    name = serializers.CharField(source="startup.name", read_only=True)
    industry = serializers.CharField(source="startup.industry", read_only=True)
    startup_description = serializers.SerializerMethodField()
    location = serializers.SerializerMethodField()
    logo = serializers.ImageField(read_only=True)
    public_profile_url = serializers.SerializerMethodField()
    funding = serializers.SerializerMethodField()
    match = serializers.SerializerMethodField()
    is_shortlisted = serializers.BooleanField(read_only=True)
    shortlist_id = serializers.IntegerField(read_only=True, allow_null=True)
    shortlist_note = serializers.CharField(read_only=True, allow_null=True)

    class Meta:
        from fundraising.models import FundraisingProfile

        model = FundraisingProfile
        fields = [
            "id", "profile_slug", "public_profile_url", "name", "industry",
            "location", "city", "state", "country", "stage", "tagline", "logo",
            "startup_description", "business_models", "funding",
            "published_at", "updated_at", "profile_completeness", "match",
            "is_shortlisted", "shortlist_id", "shortlist_note",
        ]
        read_only_fields = fields

    def get_startup_description(self, obj):
        return obj.description or obj.startup.description

    def get_location(self, obj):
        return ", ".join(value for value in (obj.city, obj.state, obj.country) if value) or obj.startup.location

    def get_public_profile_url(self, obj):
        return f"/fundraising/{obj.profile_slug}/"

    def get_funding(self, obj):
        if not obj.funding_visible:
            return None
        if obj.latest_funding_amount is None:
            return None
        status_labels = dict(FundingRequirement.FUNDRAISING_STATUSES)
        stage_labels = dict(FundingRequirement.FUNDING_STAGES)
        type_labels = dict(FundingRequirement.FUNDING_TYPES)
        return {
            "amount": f"{obj.latest_funding_amount:.2f}",
            "currency": obj.latest_funding_currency,
            "stage": obj.latest_funding_stage,
            "stage_label": stage_labels.get(obj.latest_funding_stage, ""),
            "funding_type": obj.latest_funding_type,
            "funding_type_label": type_labels.get(obj.latest_funding_type, ""),
            "status": obj.latest_fundraising_status,
            "status_label": status_labels.get(obj.latest_fundraising_status, ""),
            "previous_funding": (
                f"{obj.latest_previous_funding:.2f}"
                if obj.latest_previous_funding is not None
                else None
            ),
        }

    def get_match(self, obj):
        investor = self.context["investor"]
        return score_criteria(investor, obj)


class InvestorShortlistItemSerializer(serializers.ModelSerializer):
    startup = DiscoveryStartupSerializer(
        source="fundraising_profile", read_only=True
    )

    class Meta:
        model = InvestorShortlistItem
        fields = ["id", "private_note", "created_at", "updated_at", "startup"]
        read_only_fields = ["id", "created_at", "updated_at", "startup"]

    def validate_private_note(self, value):
        if len(value) > 5000:
            raise serializers.ValidationError(
                "Private notes cannot exceed 5,000 characters."
            )
        return value


class InvestorStartupVisitSerializer(serializers.ModelSerializer):
    startup = DiscoveryStartupSerializer(
        source="fundraising_profile", read_only=True
    )

    class Meta:
        model = InvestorStartupVisit
        fields = ["visited_at", "startup"]
        read_only_fields = fields


class ProfileSlugSerializer(serializers.Serializer):
    profile_slug = serializers.SlugField(max_length=220)


class ShortlistNoteSerializer(serializers.Serializer):
    private_note = serializers.CharField(
        required=True, allow_blank=True, max_length=5000
    )
