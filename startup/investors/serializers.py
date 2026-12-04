from pathlib import Path

from rest_framework import serializers

from .models import (
    InvestmentApproach,
    InvestmentCapacity,
    InvestmentPreferences,
    InvestorPortfolioEntry,
    InvestorProfile,
)


class InvestorProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    profile_completion = serializers.SerializerMethodField()

    def validate_profile_picture(self, picture):
        extension = Path(picture.name).suffix.lower()
        picture.seek(0)
        header = picture.read(12)
        picture.seek(0)
        valid_signature = (
            header.startswith(b"\xff\xd8\xff")
            if extension in {".jpg", ".jpeg"}
            else header.startswith(b"\x89PNG\r\n\x1a\n")
            if extension == ".png"
            else header.startswith(b"RIFF") and header[8:12] == b"WEBP"
            if extension == ".webp"
            else False
        )
        if not valid_signature:
            raise serializers.ValidationError(
                "Upload a valid JPEG, PNG, or WebP profile picture."
            )
        return picture

    class Meta:
        model = InvestorProfile
        fields = [
            "id", "public_id", "category", "investor_type", "full_name", "organization_name",
            "designation", "contact_number", "city", "state", "country",
            "website", "linkedin_url", "short_description", "description",
            "profile_picture",
            "visibility", "email", "profile_completion", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "public_id", "email", "profile_completion", "created_at", "updated_at",
        ]

    def get_profile_completion(self, obj):
        required = [
            bool(obj.full_name.strip()),
            bool(obj.city.strip()),
            bool(obj.country.strip()),
            bool(obj.short_description.strip()),
        ]
        return round(sum(required) * 100 / len(required))

    def validate(self, attrs):
        category = attrs.get("category", self.instance.category if self.instance else None)
        organization = attrs.get(
            "organization_name",
            self.instance.organization_name if self.instance else "",
        )
        if category == "ORGANIZATION" and not organization.strip():
            raise serializers.ValidationError(
                {"organization_name": "Organization accounts need an organization name."}
            )
        return attrs


class InvestmentPreferencesSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvestmentPreferences
        fields = [
            "industries", "stages", "funding_types", "business_models",
            "countries", "regions", "cities", "open_to_international", "notes",
        ]

    def validate(self, attrs):
        for field in (
            "industries", "stages", "funding_types", "business_models",
            "countries", "regions", "cities",
        ):
            value = attrs.get(field, getattr(self.instance, field, []) if self.instance else [])
            if not isinstance(value, list) or any(
                not isinstance(item, str) or not item.strip() for item in value
            ):
                raise serializers.ValidationError(
                    {field: "Provide a list of non-empty text values."}
                )
            if len(value) > 100:
                raise serializers.ValidationError(
                    {field: "No more than 100 values are allowed."}
                )
        return attrs


class InvestmentCapacitySerializer(serializers.ModelSerializer):
    class Meta:
        model = InvestmentCapacity
        fields = [
            "minimum_amount", "maximum_amount", "typical_amount", "currency",
            "annual_investment_count", "strict_investment_range", "display_on_profile",
        ]

    def validate_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isalpha():
            raise serializers.ValidationError("Currency must be a three-letter code.")
        return value

    def validate(self, attrs):
        values = {
            field: attrs.get(field, getattr(self.instance, field, None) if self.instance else None)
            for field in ("minimum_amount", "maximum_amount", "typical_amount")
        }
        minimum = values["minimum_amount"]
        maximum = values["maximum_amount"]
        typical = values["typical_amount"]
        strict_range = attrs.get(
            "strict_investment_range",
            self.instance.strict_investment_range if self.instance else False,
        )
        if minimum is not None and maximum is not None and minimum > maximum:
            raise serializers.ValidationError(
                {"maximum_amount": "Maximum investment must be at least the minimum."}
            )
        if typical is not None and minimum is not None and typical < minimum:
            raise serializers.ValidationError(
                {"typical_amount": "Typical investment cannot be below the minimum."}
            )
        if typical is not None and maximum is not None and typical > maximum:
            raise serializers.ValidationError(
                {"typical_amount": "Typical investment cannot exceed the maximum."}
            )
        if strict_range and (minimum is None or maximum is None):
            raise serializers.ValidationError(
                {"strict_investment_range": "Set both minimum and maximum amounts for a strict range."}
            )
        return attrs


class InvestorPortfolioSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvestorPortfolioEntry
        fields = [
            "id", "company_name", "industry", "stage", "investment_year",
            "website", "description", "visibility", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class InvestmentApproachSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvestmentApproach
        fields = [
            "philosophy", "value_add", "decision_process",
            "typical_timeline", "involvement",
        ]


class PublicInvestorProfileSerializer(serializers.ModelSerializer):
    capacity = serializers.SerializerMethodField()
    preferences = serializers.SerializerMethodField()
    approach = serializers.SerializerMethodField()
    portfolio = serializers.SerializerMethodField()

    class Meta:
        model = InvestorProfile
        fields = [
            "public_id", "category", "investor_type", "full_name",
            "organization_name", "designation", "city", "state", "country",
            "profile_picture",
            "website", "linkedin_url", "short_description", "description",
            "capacity", "preferences", "approach", "portfolio",
        ]

    def get_capacity(self, obj):
        try:
            capacity = obj.capacity
        except InvestmentCapacity.DoesNotExist:
            return None
        if not capacity.display_on_profile:
            return None
        return {
            "minimum_amount": capacity.minimum_amount,
            "maximum_amount": capacity.maximum_amount,
            "currency": capacity.currency,
        }

    def get_preferences(self, obj):
        try:
            preferences = obj.preferences
        except InvestmentPreferences.DoesNotExist:
            return None
        return {
            "industries": preferences.industries,
            "stages": preferences.stages,
            "funding_types": preferences.funding_types,
            "business_models": preferences.business_models,
            "countries": preferences.countries,
            "regions": preferences.regions,
            "cities": preferences.cities,
            "open_to_international": preferences.open_to_international,
        }

    def get_approach(self, obj):
        try:
            approach = obj.approach
        except InvestmentApproach.DoesNotExist:
            return None
        return {
            "philosophy": approach.philosophy,
            "value_add": approach.value_add,
            "decision_process": approach.decision_process,
            "typical_timeline": approach.typical_timeline,
            "involvement": approach.involvement,
        }

    def get_portfolio(self, obj):
        return [
            {
                "company_name": entry.company_name,
                "industry": entry.industry,
                "stage": entry.stage,
                "investment_year": entry.investment_year,
                "website": entry.website,
                "description": entry.description,
            }
            for entry in obj.portfolio.filter(visibility="PUBLIC")
        ]
