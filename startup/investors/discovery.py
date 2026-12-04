from django.db.models import (
    BooleanField,
    Case,
    CharField,
    DecimalField,
    Exists,
    ExpressionWrapper,
    F,
    FloatField,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Value,
    When,
)
from django.db.models.fields.json import JSONField
from django.db.models.functions import Cast
from rest_framework import serializers
from rest_framework.pagination import PageNumberPagination

from fundraising.models import (
    FundingRequirement,
    FundraisingDocument,
    FundraisingProfile,
    FundraisingTeamMember,
    ProductShowcase,
    StartupAchievement,
)
from .models import InvestorShortlistItem
from .recommendations import (
    INDUSTRY_ALIASES,
    STAGE_RANKS,
    WEIGHTS,
    industry_values,
    normalize_funding_type,
    normalize_stage,
)


INDUSTRIES = (
    "AI", "Healthcare", "FinTech", "EdTech", "AgriTech", "E-commerce",
    "SaaS", "CleanTech", "Biotechnology", "Manufacturing", "Other",
)
STAGES = (
    "IDEA", "MVP", "EARLY", "GROWTH", "PRE_SEED", "SEED", "SERIES_A",
    "SERIES_B", "SERIES_C", "SERIES_C_PLUS",
)
PRODUCT_STAGES = ("IDEA", "PROTOTYPE", "MVP", "LAUNCHED", "ESTABLISHED")
SORTS = (
    "relevant", "recently_published", "recently_updated",
    "funding_high", "funding_low", "completeness",
)
PRODUCT_STAGE_ALIASES = {
    "IDEA": ("Idea", "Concept"),
    "PROTOTYPE": ("Prototype", "Prototyping"),
    "MVP": ("MVP", "Minimum viable product"),
    "LAUNCHED": ("Launched", "Live"),
    "ESTABLISHED": ("Established", "Mature"),
}
PROFILE_STAGE_VALUES = {"IDEA", "MVP", "EARLY", "GROWTH"}
FUNDING_STAGE_VALUES = {
    "PRE_SEED": ("PRE_SEED",),
    "SEED": ("SEED",),
    "SERIES_A": ("SERIES_A",),
    "SERIES_B": ("SERIES_B",),
    "SERIES_C": ("SERIES_C",),
    "SERIES_C_PLUS": ("SERIES_C",),
}
FUNDING_VISIBLE = Q(
    section_visibility__funding__in=("PUBLIC", "RESTRICTED")
)


class DiscoveryFilterSerializer(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=True, max_length=150)
    industry = serializers.ListField(
        child=serializers.ChoiceField(choices=INDUSTRIES),
        required=False,
        max_length=11,
    )
    stage = serializers.ListField(
        child=serializers.ChoiceField(choices=STAGES),
        required=False,
        max_length=10,
    )
    product_stage = serializers.ChoiceField(
        choices=PRODUCT_STAGES, required=False
    )
    funding_min = serializers.DecimalField(
        max_digits=16, decimal_places=2, min_value=0, required=False
    )
    funding_max = serializers.DecimalField(
        max_digits=16, decimal_places=2, min_value=0, required=False
    )
    currency = serializers.RegexField(r"^[A-Za-z]{3}$", required=False)
    country = serializers.CharField(required=False, allow_blank=True, max_length=100)
    state = serializers.CharField(required=False, allow_blank=True, max_length=100)
    city = serializers.CharField(required=False, allow_blank=True, max_length=100)
    funding_type = serializers.ChoiceField(
        choices=[choice[0] for choice in FundingRequirement.FUNDING_TYPES],
        required=False,
    )
    fundraising_status = serializers.ChoiceField(
        choices=[choice[0] for choice in FundingRequirement.FUNDRAISING_STATUSES],
        required=False,
    )
    currently_fundraising = serializers.BooleanField(required=False)
    previously_funded = serializers.BooleanField(required=False)
    revenue_generating = serializers.BooleanField(required=False)
    has_paying_customers = serializers.BooleanField(required=False)
    complete_team = serializers.BooleanField(required=False)
    public_pitch_deck = serializers.BooleanField(required=False)
    sort = serializers.ChoiceField(choices=SORTS, required=False, default="relevant")

    def validate(self, attrs):
        minimum = attrs.get("funding_min")
        maximum = attrs.get("funding_max")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise serializers.ValidationError(
                {"funding_max": "Maximum funding must be at least the minimum."}
            )
        if (
            (minimum is not None or maximum is not None)
            and not attrs.get("currency")
        ):
            raise serializers.ValidationError({
                "currency": "Specify a currency when filtering funding amounts."
            })
        if "currency" in attrs:
            attrs["currency"] = attrs["currency"].upper()
        return attrs


class DiscoveryPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 50


def _industry_filter(values):
    result = Q(pk__isnull=True)
    for industry in values:
        if industry == "Other":
            other = ~Q(startup__industry__isnull=True) & ~Q(startup__industry="")
            for label, aliases in INDUSTRY_ALIASES.items():
                for alias in (label,) + aliases:
                    other &= ~Q(startup__industry__iexact=alias)
            for value in INDUSTRIES[:-1]:
                other &= ~Q(startup__industry__iexact=value)
            result |= other
        else:
            aliases = INDUSTRY_ALIASES.get(industry, (industry,))
            for alias in (industry,) + aliases:
                result |= Q(startup__industry__iexact=alias)
    return result


def _profile_stage_values(stages):
    return [stage for stage in stages if stage in PROFILE_STAGE_VALUES]


def _funding_stage_values(stages):
    return [
        funding_stage
        for stage in stages
        for funding_stage in FUNDING_STAGE_VALUES.get(stage, ())
    ]


def _industry_score_condition(industry_preferences):
    condition = Q(pk__isnull=True)
    for industry in industry_preferences:
        for alias in industry_values(industry):
            condition |= Q(startup__industry__iexact=alias)
    return condition


def _stage_score_conditions(stage_preferences):
    ranks = {
        STAGE_RANKS.get(normalize_stage(stage))
        for stage in stage_preferences
    }
    ranks.discard(None)
    if not ranks:
        return Q(pk__isnull=True), Q(pk__isnull=True)
    exact = Q(profile_stage_rank__in=ranks) | (
        FUNDING_VISIBLE & Q(funding_stage_rank__in=ranks)
    )
    adjacent = {
        rank + offset
        for rank in ranks
        for offset in (-1, 1)
        if 0 <= rank + offset <= 5
    } - ranks
    near = (
        Q(profile_stage_rank__in=adjacent)
        | (FUNDING_VISIBLE & Q(funding_stage_rank__in=adjacent))
    ) if adjacent else Q(pk__isnull=True)
    return exact, near


def _business_model_condition(values):
    condition = Q(pk__isnull=True)
    for value in values:
        condition |= Q(business_models_text__icontains=f'"{value}"')
    return condition


def _amount_score_expression(investor):
    capacity = getattr(investor, "capacity", None)
    if not capacity or (
        capacity.minimum_amount is None and capacity.maximum_amount is None
    ):
        return Value(0.0, output_field=FloatField())

    available = (
        Q(latest_funding_amount__isnull=False)
        & Q(latest_funding_amount__gt=0)
        & Q(latest_funding_currency=capacity.currency)
        & FUNDING_VISIBLE
    )
    amount = Cast(F("latest_funding_amount"), FloatField())
    clauses = []
    if capacity.minimum_amount is not None and capacity.maximum_amount is not None:
        clauses.append(When(
            available
            & Q(
                latest_funding_amount__gte=capacity.minimum_amount,
                latest_funding_amount__lte=capacity.maximum_amount,
            ),
            then=Value(1.0),
        ))
        clauses.append(When(
            available & Q(latest_funding_amount__lt=capacity.minimum_amount),
            then=ExpressionWrapper(
                amount / Value(float(capacity.minimum_amount)),
                output_field=FloatField(),
            ),
        ))
        clauses.append(When(
            available & Q(latest_funding_amount__gt=capacity.maximum_amount),
            then=ExpressionWrapper(
                Value(float(capacity.maximum_amount)) / amount,
                output_field=FloatField(),
            ),
        ))
    elif capacity.minimum_amount is not None:
        clauses.extend([
            When(available & Q(latest_funding_amount__gte=capacity.minimum_amount), then=Value(1.0)),
            When(
                available & Q(latest_funding_amount__lt=capacity.minimum_amount),
                then=ExpressionWrapper(
                    amount / Value(float(capacity.minimum_amount)),
                    output_field=FloatField(),
                ),
            ),
        ])
    else:
        clauses.extend([
            When(available & Q(latest_funding_amount__lte=capacity.maximum_amount), then=Value(1.0)),
            When(
                available & Q(latest_funding_amount__gt=capacity.maximum_amount),
                then=ExpressionWrapper(
                    Value(float(capacity.maximum_amount)) / amount,
                    output_field=FloatField(),
                ),
            ),
        ])
    return Case(*clauses, default=Value(0.0), output_field=FloatField())


def annotate_discovery_queryset(queryset, investor):
    latest_requirement = FundingRequirement.objects.filter(
        fundraising_profile=OuterRef("pk"),
        is_draft=False,
    ).order_by("-updated_at", "-id")
    latest_achievement = StartupAchievement.objects.filter(
        profile=OuterRef("pk")
    ).order_by("-id")
    products = ProductShowcase.objects.filter(
        profile=OuterRef("pk")
    ).exclude(product_name="")
    team = FundraisingTeamMember.objects.filter(
        profile=OuterRef("pk"),
        public_consent=True,
    ).exclude(full_name="").exclude(designation="")
    shortlist = InvestorShortlistItem.objects.filter(
        investor=investor,
        fundraising_profile=OuterRef("pk"),
    )

    queryset = queryset.annotate(
        latest_funding_amount=Subquery(
            latest_requirement.values("funding_amount")[:1],
            output_field=DecimalField(max_digits=16, decimal_places=2),
        ),
        latest_funding_currency=Subquery(
            latest_requirement.values("currency")[:1],
            output_field=CharField(),
        ),
        latest_funding_stage=Subquery(
            latest_requirement.values("funding_stage")[:1],
            output_field=CharField(),
        ),
        latest_funding_type=Subquery(
            latest_requirement.values("funding_type")[:1],
            output_field=CharField(),
        ),
        latest_fundraising_status=Subquery(
            latest_requirement.values("fundraising_status")[:1],
            output_field=CharField(),
        ),
        latest_funding_purpose=Subquery(
            latest_requirement.values("funding_purpose")[:1],
            output_field=JSONField(),
        ),
        latest_funding_description=Subquery(
            latest_requirement.values("funding_description")[:1],
            output_field=CharField(),
        ),
        latest_previous_funding=Subquery(
            latest_requirement.values("previous_funding_received")[:1],
            output_field=DecimalField(max_digits=16, decimal_places=2),
        ),
        latest_revenue=Subquery(
            latest_achievement.values("revenue")[:1],
            output_field=DecimalField(max_digits=14, decimal_places=2),
        ),
        latest_customers=Subquery(
            latest_achievement.values("customers_users")[:1],
            output_field=IntegerField(),
        ),
        latest_paying_customers=Subquery(
            latest_achievement.values("paying_customers")[:1],
            output_field=IntegerField(),
        ),
        funding_visible=Case(
            When(FUNDING_VISIBLE, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        ),
        has_public_product=Exists(products),
        has_complete_public_team=Exists(team),
        is_shortlisted=Exists(shortlist),
        shortlist_id=Subquery(shortlist.values("id")[:1], output_field=IntegerField()),
        shortlist_note=Subquery(shortlist.values("private_note")[:1], output_field=CharField()),
        business_models_text=Cast("business_models", CharField()),
        funding_purpose_text=Cast("latest_funding_purpose", CharField()),
        profile_stage_rank=Case(
            When(stage="IDEA", then=Value(0)),
            When(stage="MVP", then=Value(1)),
            When(stage="EARLY", then=Value(2)),
            When(stage="GROWTH", then=Value(3)),
            default=Value(-10),
            output_field=IntegerField(),
        ),
        funding_stage_rank=Case(
            When(latest_funding_stage="PRE_SEED", then=Value(1)),
            When(latest_funding_stage="SEED", then=Value(2)),
            When(latest_funding_stage="SERIES_A", then=Value(3)),
            When(latest_funding_stage="SERIES_B", then=Value(4)),
            When(latest_funding_stage__in=("SERIES_C", "OTHER"), then=Value(5)),
            default=Value(-10),
            output_field=IntegerField(),
        ),
        previously_funded=(
            FUNDING_VISIBLE
            & Exists(FundingRequirement.objects.filter(
                fundraising_profile=OuterRef("pk"),
                is_draft=False,
                previous_funding_received__gt=0,
            ))
        ) | (
            Q(section_visibility__traction__in=("PUBLIC", "RESTRICTED"))
            & Exists(StartupAchievement.objects.filter(
                profile=OuterRef("pk"),
                previous_funding__gt=0,
            ))
        ),
        revenue_generating=Case(
            When(latest_revenue__gt=0, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        ),
        has_paying_customers=Case(
            When(latest_paying_customers__gt=0, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        ),
        has_public_pitch_deck=Exists(FundraisingDocument.objects.filter(
            profile=OuterRef("pk"),
            document_type="PITCH_DECK",
            visibility="PUBLIC",
        )),
    )

    # Keep readiness sorting in SQL instead of materializing profiles to Python.
    overview_ready = (
        ~Q(startup__name="")
        & ~Q(startup__industry="")
        & ( ~Q(description="") | ~Q(startup__description="") )
        & ~Q(stage="")
    )
    problem_ready = ~Q(problem_statement="") & ~Q(proposed_solution="")
    has_funding_overview = (
        Q(latest_funding_amount__gt=0)
        & ~Q(latest_funding_stage="")
        & ~Q(latest_funding_type="")
    )
    has_funding_purpose = (
        ~Q(funding_purpose_text="[]")
        & ~Q(latest_funding_description="")
    )
    queryset = queryset.annotate(
        completeness_overview=Case(
            When(overview_ready, then=Value(1)), default=Value(0),
            output_field=IntegerField(),
        ),
        completeness_problem=Case(
            When(
                problem_ready
                & Q(section_visibility__problem_solution__in=("PUBLIC", "RESTRICTED")),
                then=Value(1),
            ),
            default=Value(0),
            output_field=IntegerField(),
        ),
        completeness_product=Case(
            When(
                Q(has_public_product=True)
                & Q(section_visibility__products__in=("PUBLIC", "RESTRICTED")),
                then=Value(1),
            ),
            default=Value(0),
            output_field=IntegerField(),
        ),
        completeness_team=Case(
            When(
                Q(has_complete_public_team=True)
                & Q(section_visibility__team__in=("PUBLIC", "RESTRICTED")),
                then=Value(1),
            ),
            default=Value(0),
            output_field=IntegerField(),
        ),
        completeness_funding=Case(
            When(
                has_funding_overview & FUNDING_VISIBLE,
                then=Value(1),
            ),
            default=Value(0),
            output_field=IntegerField(),
        ),
        completeness_purpose=Case(
            When(
                has_funding_purpose & FUNDING_VISIBLE,
                then=Value(1),
            ),
            default=Value(0),
            output_field=IntegerField(),
        ),
    ).annotate(
        profile_completeness=ExpressionWrapper(
            (
                F("completeness_overview")
                + F("completeness_problem")
                + F("completeness_product")
                + F("completeness_team")
                + F("completeness_funding")
                + F("completeness_purpose")
            ) * Value(100.0 / 6),
            output_field=FloatField(),
        )
    )

    preferences = getattr(investor, "preferences", None)
    industry_preferences = preferences.industries if preferences else []
    stage_preferences = preferences.stages if preferences else []
    type_preferences = preferences.funding_types if preferences else []
    model_preferences = preferences.business_models if preferences else []
    locations = (
        preferences.cities + preferences.regions + preferences.countries
        if preferences else []
    )
    exact_stage, near_stage = _stage_score_conditions(stage_preferences)
    industry_condition = _industry_score_condition(industry_preferences)
    funding_type_condition = Q(pk__isnull=True)
    if type_preferences:
        funding_type_condition = Q(
            latest_funding_type__in={
                normalize_funding_type(value) for value in type_preferences
            }
        )
    model_condition = _business_model_condition(model_preferences)

    location_condition = Q(pk__isnull=True)
    for city in preferences.cities if preferences else ():
        location_condition |= Q(city__iexact=city) | Q(
            startup__location__icontains=city
        )
    for region in preferences.regions if preferences else ():
        location_condition |= Q(state__iexact=region) | Q(
            startup__location__icontains=region
        )
    for country in preferences.countries if preferences else ():
        location_condition |= Q(country__iexact=country) | Q(
            startup__location__icontains=country
        )
    location_clauses = []
    if locations:
        location_clauses.append(When(location_condition, then=Value(1.0)))
    if preferences and preferences.open_to_international:
        location_clauses.append(When(
            ~Q(country="") & Q(country__isnull=False),
            then=Value(0.5),
        ))

    score_fields = {
        "industry_score": Case(
            When(industry_condition, then=Value(1.0)),
            default=Value(0.0), output_field=FloatField(),
        ),
        "stage_score": Case(
            When(exact_stage, then=Value(1.0)),
            When(near_stage, then=Value(0.5)),
            default=Value(0.0), output_field=FloatField(),
        ),
        "amount_score": _amount_score_expression(investor),
        "location_score": Case(
            *location_clauses,
            default=Value(0.0), output_field=FloatField(),
        ),
        "funding_type_score": Case(
            When(FUNDING_VISIBLE & funding_type_condition, then=Value(1.0)),
            default=Value(0.0), output_field=FloatField(),
        ),
        "business_model_score": Case(
            When(model_condition, then=Value(1.0)),
            default=Value(0.0), output_field=FloatField(),
        ),
    }
    queryset = queryset.annotate(**score_fields).annotate(
        match_score=ExpressionWrapper(
            sum(
                F(f"{criterion}_score") * Value(weight)
                for criterion, weight in WEIGHTS.items()
            ),
            output_field=FloatField(),
        ),
        strict_range_compatible=Value(True, output_field=BooleanField()),
    )

    capacity = getattr(investor, "capacity", None)
    if capacity and capacity.strict_investment_range:
        strict_match = (
            Q(latest_funding_amount__gte=capacity.minimum_amount)
            & Q(latest_funding_amount__lte=capacity.maximum_amount)
            & Q(latest_funding_currency=capacity.currency)
            & FUNDING_VISIBLE
        )
        queryset = queryset.annotate(
            strict_range_compatible=Case(
                When(strict_match, then=Value(True)),
                default=Value(False),
                output_field=BooleanField(),
            )
        ).annotate(
            match_score=Case(
                When(strict_range_compatible=False, then=Value(0.0)),
                default=F("match_score"),
                output_field=FloatField(),
            )
        )
    return queryset


def visible_discovery_profiles(investor):
    queryset = FundraisingProfile.objects.filter(
        status="PUBLISHED",
        profile_slug__isnull=False,
    ).filter(
        Q(section_visibility__startup_overview__in=("PUBLIC", "RESTRICTED"))
    ).exclude(profile_slug="").select_related(
        "startup",
    )
    return annotate_discovery_queryset(queryset, investor)


def apply_discovery_filters(queryset, params):
    search = params.get("search", "").strip()
    if search:
        product_match = ProductShowcase.objects.filter(
            profile=OuterRef("pk")
        ).filter(
            Q(product_name__icontains=search)
            | Q(description__icontains=search)
        )
        queryset = queryset.filter(
            Q(startup__name__icontains=search)
            | Q(startup__industry__icontains=search)
            | Q(startup__description__icontains=search)
            | Q(description__icontains=search)
            | Q(tagline__icontains=search)
            | (
                Q(section_visibility__problem_solution__in=("PUBLIC", "RESTRICTED"))
                & (
                    Q(problem_statement__icontains=search)
                    | Q(proposed_solution__icontains=search)
                )
            )
            | (
                Q(section_visibility__products__in=("PUBLIC", "RESTRICTED"))
                & Exists(product_match)
            )
        )

    industries = params.get("industry", [])
    if industries:
        queryset = queryset.filter(_industry_filter(industries))

    stages = params.get("stage", [])
    if stages:
        stage_query = Q(stage__in=_profile_stage_values(stages))
        funding_stages = _funding_stage_values(stages)
        if funding_stages:
            stage_query |= FUNDING_VISIBLE & Q(
                latest_funding_stage__in=funding_stages
            )
        queryset = queryset.filter(stage_query)

    product_stage = params.get("product_stage")
    if product_stage:
        product_match = ProductShowcase.objects.filter(
            profile=OuterRef("pk"),
        )
        product_stage_query = Q(pk__isnull=True)
        for value in PRODUCT_STAGE_ALIASES[product_stage]:
            product_stage_query |= Q(
                development_stage__iexact=value
            )
        product_match = product_match.filter(product_stage_query)
        queryset = queryset.filter(
            section_visibility__products__in=("PUBLIC", "RESTRICTED"),
        ).filter(Exists(product_match))

    funding_filters = {}
    if params.get("funding_min") is not None:
        funding_filters["latest_funding_amount__gte"] = params["funding_min"]
    if params.get("funding_max") is not None:
        funding_filters["latest_funding_amount__lte"] = params["funding_max"]
    if params.get("currency"):
        funding_filters["latest_funding_currency"] = params["currency"]
    if params.get("funding_type"):
        funding_filters["latest_funding_type"] = params["funding_type"]
    fundraising_status = params.get("fundraising_status")
    if (
        params.get("currently_fundraising") is True
        and fundraising_status
        and fundraising_status != "ACTIVE"
    ):
        raise serializers.ValidationError({
            "fundraising_status": (
                "A currently-fundraising filter cannot be combined with another status."
            )
        })
    if fundraising_status:
        funding_filters["latest_fundraising_status"] = params["fundraising_status"]
    if params.get("currently_fundraising") is True:
        funding_filters["latest_fundraising_status"] = "ACTIVE"
    if funding_filters:
        queryset = queryset.filter(FUNDING_VISIBLE, **funding_filters)

    for field in ("country", "state", "city"):
        value = params.get(field, "").strip()
        if value:
            queryset = queryset.filter(
                Q(**{f"{field}__icontains": value})
                | Q(startup__location__icontains=value)
            )

    if params.get("previously_funded") is not None:
        queryset = queryset.filter(
            Q(FUNDING_VISIBLE)
            | Q(section_visibility__traction__in=("PUBLIC", "RESTRICTED"))
        )
        queryset = queryset.filter(previously_funded=params["previously_funded"])
    if params.get("revenue_generating") is not None:
        queryset = queryset.filter(
            section_visibility__traction__in=("PUBLIC", "RESTRICTED")
        )
        queryset = queryset.filter(revenue_generating=params["revenue_generating"])
    if params.get("has_paying_customers") is not None:
        queryset = queryset.filter(
            section_visibility__traction__in=("PUBLIC", "RESTRICTED")
        )
        queryset = queryset.filter(has_paying_customers=params["has_paying_customers"])
    if params.get("complete_team") is not None:
        queryset = queryset.filter(
            section_visibility__team__in=("PUBLIC", "RESTRICTED")
        )
        queryset = queryset.filter(
            has_complete_public_team=params["complete_team"]
        )
    if params.get("public_pitch_deck") is not None:
        queryset = queryset.filter(
            has_public_pitch_deck=params["public_pitch_deck"],
            section_visibility__documents__in=("PUBLIC", "RESTRICTED"),
        )

    return queryset


def order_discovery_queryset(queryset, sort):
    if sort == "recently_published":
        return queryset.order_by(F("published_at").desc(nulls_last=True), "-id")
    if sort == "recently_updated":
        return queryset.order_by("-updated_at", "-id")
    if sort == "funding_high":
        return queryset.order_by(
            Case(
                When(FUNDING_VISIBLE, then=F("latest_funding_amount")),
                default=Value(None, output_field=DecimalField(
                    max_digits=16, decimal_places=2
                )),
                output_field=DecimalField(max_digits=16, decimal_places=2),
            ).desc(nulls_last=True),
            "-id",
        )
    if sort == "funding_low":
        return queryset.order_by(
            Case(
                When(FUNDING_VISIBLE, then=F("latest_funding_amount")),
                default=Value(None, output_field=DecimalField(
                    max_digits=16, decimal_places=2
                )),
                output_field=DecimalField(max_digits=16, decimal_places=2),
            ).asc(nulls_last=True),
            "-id",
        )
    if sort == "completeness":
        return queryset.order_by("-profile_completeness", "-published_at", "-id")
    return queryset.order_by("-match_score", "-published_at", "-id")
