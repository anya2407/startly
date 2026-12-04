WEIGHTS = {
    "industry": 30,
    "stage": 20,
    "amount": 20,
    "location": 10,
    "funding_type": 10,
    "business_model": 10,
}

INDUSTRY_ALIASES = {
    "AI": ("AI", "Artificial Intelligence", "Machine Learning"),
    "Healthcare": ("Healthcare", "HealthTech", "MedTech", "Digital Health"),
    "FinTech": ("FinTech", "Financial Technology"),
    "EdTech": ("EdTech", "Education Technology"),
    "AgriTech": ("AgriTech", "Agritech", "Agriculture Technology"),
    "E-commerce": ("E-commerce", "Ecommerce", "Online Retail"),
    "SaaS": ("SaaS", "Software as a Service"),
    "CleanTech": ("CleanTech", "Cleantech", "ClimateTech", "Renewable Energy"),
    "Biotechnology": ("Biotechnology", "Biotech"),
    "Manufacturing": ("Manufacturing", "Industrial"),
}

STAGE_RANKS = {
    "IDEA": 0,
    "MVP": 1,
    "PRE_SEED": 1,
    "SEED": 2,
    "EARLY": 2,
    "SERIES_A": 3,
    "GROWTH": 3,
    "SERIES_B": 4,
    "SERIES_C": 5,
    "SERIES_C_PLUS": 5,
    "OTHER": None,
}


def normalize(value):
    return " ".join(str(value or "").strip().casefold().replace("_", " ").split())


def industry_values(value):
    for label, aliases in INDUSTRY_ALIASES.items():
        if normalize(value) in {normalize(alias) for alias in aliases}:
            return (label,) + aliases
    return (str(value or "").strip(),)


def normalize_stage(value):
    normalized = normalize(value).replace("-", " ").replace("+", " plus")
    aliases = {
        "pre seed": "PRE_SEED",
        "preseed": "PRE_SEED",
        "series a": "SERIES_A",
        "series b": "SERIES_B",
        "series c": "SERIES_C",
        "series c and beyond": "SERIES_C_PLUS",
        "series c plus": "SERIES_C_PLUS",
    }
    if normalized in aliases:
        return aliases[normalized]
    return normalized.upper().replace(" ", "_")


def normalize_funding_type(value):
    normalized = normalize(value)
    aliases = {
        "equity funding": "EQUITY",
        "debt funding": "DEBT",
        "convertible funding": "CONVERTIBLE",
    }
    return aliases.get(normalized, normalized.upper().replace(" ", "_"))


def _values_match(candidate, preferences):
    target = normalize(candidate)
    return bool(target and any(normalize(value) == target for value in preferences))


def _amount_compatibility(investor, profile):
    capacity = getattr(investor, "capacity", None)
    if profile.section_visibility.get("funding") not in {"PUBLIC", "RESTRICTED"}:
        return 0.0, False
    amount = getattr(profile, "latest_funding_amount", None)
    currency = getattr(profile, "latest_funding_currency", None)
    if not capacity or amount is None or amount <= 0 or not currency:
        return 0.0, False
    if currency.upper() != capacity.currency.upper():
        return 0.0, False

    minimum = capacity.minimum_amount
    maximum = capacity.maximum_amount
    if minimum is None and maximum is None:
        return 0.0, False
    if minimum is not None and amount < minimum:
        return min(float(amount / minimum), 1.0) if minimum else 0.0, False
    if maximum is not None and amount > maximum:
        return min(float(maximum / amount), 1.0) if amount else 0.0, False
    return 1.0, True


def score_criteria(investor, profile):
    preferences = getattr(investor, "preferences", None)
    industry_preferences = preferences.industries if preferences else []
    stage_preferences = preferences.stages if preferences else []
    funding_type_preferences = preferences.funding_types if preferences else []
    business_model_preferences = preferences.business_models if preferences else []
    city_preferences = preferences.cities if preferences else []
    region_preferences = preferences.regions if preferences else []
    country_preferences = preferences.countries if preferences else []
    industry = profile.startup.industry
    profile_models = profile.business_models or []
    funding_visible = (
        profile.section_visibility.get("funding") in {"PUBLIC", "RESTRICTED"}
    )

    industry_score = 0.0
    if industry_preferences:
        candidate_values = {normalize(value) for value in industry_values(industry)}
        industry_score = float(any(
            normalize(value) in candidate_values for value in industry_preferences
        ))

    candidate_ranks = {
        STAGE_RANKS.get(normalize_stage(profile.stage)),
    }
    if funding_visible:
        candidate_ranks.add(
            STAGE_RANKS.get(normalize_stage(profile.latest_funding_stage))
        )
    candidate_ranks.discard(None)
    preferred_ranks = {
        STAGE_RANKS.get(normalize_stage(value)) for value in stage_preferences
    }
    preferred_ranks.discard(None)
    stage_score = 0.0
    if preferred_ranks and candidate_ranks:
        distance = min(
            abs(candidate - preferred)
            for candidate in candidate_ranks
            for preferred in preferred_ranks
        )
        stage_score = 1.0 if distance == 0 else 0.5 if distance == 1 else 0.0

    amount_score, amount_in_range = _amount_compatibility(investor, profile)

    locations = [
        profile.city,
        profile.state,
        profile.country,
    ]
    preferred_locations = city_preferences + region_preferences + country_preferences
    location_match = any(
        _values_match(location, preferred_locations) for location in locations
    )
    startup_location = profile.startup.location or ""
    if not location_match and startup_location:
        location_match = any(
            normalize(value) in normalize(startup_location)
            for value in preferred_locations
            if normalize(value)
        )
    location_score = 1.0 if location_match else 0.0
    if not location_match and preferences and preferences.open_to_international:
        location_score = 0.5 if profile.country else 0.0

    funding_type_score = 0.0
    if funding_visible and funding_type_preferences and profile.latest_funding_type:
        funding_type_score = float(any(
            normalize_funding_type(value)
            == normalize_funding_type(profile.latest_funding_type)
            for value in funding_type_preferences
        ))

    business_model_score = 0.0
    if business_model_preferences and profile_models:
        business_model_score = float(any(
            normalize(value) == normalize(model)
            for value in business_model_preferences
            for model in profile_models
        ))

    scores = {
        "industry": industry_score,
        "stage": stage_score,
        "amount": amount_score,
        "location": location_score,
        "funding_type": funding_type_score,
        "business_model": business_model_score,
    }
    capacity = getattr(investor, "capacity", None)
    strict_range = bool(capacity and capacity.strict_investment_range)
    compatible = not strict_range or amount_in_range
    total = sum(scores[key] * weight for key, weight in WEIGHTS.items())
    if not compatible:
        total = 0.0

    reasons = []
    caveats = []
    if industry_score:
        reasons.append(f"Matches preferred industry: {industry}.")
    elif not industry:
        caveats.append("Industry is unavailable; industry scored 0.")
    elif industry_preferences:
        caveats.append("Industry does not match your saved preferences.")
    else:
        caveats.append("No preferred industries are saved; industry scored 0.")

    if stage_score == 1:
        reasons.append("Matches a preferred startup or funding stage.")
    elif stage_score == 0.5:
        reasons.append("Is one stage away from a preferred stage.")
    elif not candidate_ranks:
        caveats.append("Startup and funding stages are unavailable; stage scored 0.")
    elif stage_preferences:
        caveats.append("Startup and funding stages do not match your preferences.")
    else:
        caveats.append("No preferred stages are saved; stage scored 0.")

    if amount_score == 1:
        reasons.append("Funding requirement fits your investment range.")
    elif amount_score:
        reasons.append("Funding requirement is near your investment range.")
    elif not funding_visible:
        caveats.append("Funding details are private; amount scored 0.")
    elif profile.latest_funding_amount is None:
        caveats.append("Funding amount is unavailable; amount scored 0.")
    elif not capacity or (
        capacity.minimum_amount is None and capacity.maximum_amount is None
    ):
        caveats.append("No investment range is saved; amount scored 0.")
    elif capacity and profile.latest_funding_currency != capacity.currency:
        caveats.append("Funding and capacity currencies differ; amount scored 0.")
    else:
        caveats.append("Funding requirement is outside your saved range.")

    if location_score == 1:
        reasons.append("Located in a preferred city, region, or country.")
    elif location_score == 0.5:
        reasons.append("Location is outside your preferred areas, but you are open internationally.")
    elif not preferred_locations:
        caveats.append("No location preferences are saved; location scored 0.")
    elif not any(locations) and not startup_location:
        caveats.append("Startup location is unavailable; location scored 0.")
    else:
        caveats.append("No location preference matched.")

    if funding_type_score:
        reasons.append("Matches a preferred funding type.")
    elif not funding_visible:
        caveats.append("Funding type is private; funding type scored 0.")
    elif not profile.latest_funding_type:
        caveats.append("Funding type is unavailable; funding type scored 0.")
    elif funding_type_preferences:
        caveats.append("Funding type does not match your preferences.")
    else:
        caveats.append("No preferred funding types are saved; funding type scored 0.")

    if business_model_score:
        reasons.append("Matches a preferred business model.")
    elif business_model_preferences and not profile_models:
        caveats.append("Business model is unavailable; business model scored 0.")
    elif business_model_preferences:
        caveats.append("Business model does not match your preferences.")
    else:
        caveats.append("No preferred business models are saved; business model scored 0.")

    if strict_range and not compatible:
        caveats.append(
            "Outside your strict investment range; not compatible as a recommendation."
        )

    return {
        "score": round(total),
        "compatible": compatible,
        "criteria": {
            key: round(value * 100, 1) for key, value in scores.items()
        },
        "reasons": reasons,
        "caveats": caveats,
    }
