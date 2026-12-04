import os
from decimal import Decimal

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.deconstruct import deconstructible

from startups.models import Startup


def default_section_visibility():
    return {
        "startup_overview": "PUBLIC",
        "problem_solution": "PUBLIC",
        "products": "PUBLIC",
        "team": "PUBLIC",
        "traction": "RESTRICTED",
        "funding": "PUBLIC",
        "allocations": "RESTRICTED",
        "milestones": "PUBLIC",
        "documents": "RESTRICTED",
    }


def validate_logo(file):
    ext = os.path.splitext(file.name)[1].lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValidationError("Logo must be a JPG, PNG, or WebP image.")
    if file.size > 5 * 1024 * 1024:
        raise ValidationError("Logo size cannot exceed 5 MB.")


def validate_document(file):
    ext = os.path.splitext(file.name)[1].lower()
    if ext not in {".pdf", ".ppt", ".pptx", ".doc", ".docx", ".xls", ".xlsx"}:
        raise ValidationError("Unsupported document type.")
    if file.size > 10 * 1024 * 1024:
        raise ValidationError("Document size cannot exceed 10 MB.")


def validate_image(file):
    ext = os.path.splitext(file.name)[1].lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValidationError("Image must be a JPG, PNG, or WebP file.")
    if file.size > 5 * 1024 * 1024:
        raise ValidationError("Image size cannot exceed 5 MB.")


if settings.USE_SUPABASE_STORAGE:
    from storages.backends.s3 import S3Storage

    @deconstructible
    class PrivateFundraisingStorage(S3Storage):
        def __init__(self):
            options = dict(settings.STORAGES["default"]["OPTIONS"])
            options["location"] = "_private_fundraising"
            super().__init__(**options)
else:
    @deconstructible
    class PrivateFundraisingStorage(FileSystemStorage):
        def __init__(self):
            private_location = os.path.join(
                str(settings.PRIVATE_MEDIA_ROOT), "_private_fundraising"
            )
            super().__init__(location=private_location, base_url=None)


class FundraisingProfile(models.Model):
    STAGES = (
        ("IDEA", "Idea"),
        ("MVP", "MVP"),
        ("EARLY", "Early Stage"),
        ("GROWTH", "Growth"),
    )
    STATUSES = (
        ("DRAFT", "Draft"),
        ("PUBLISHED", "Published"),
        ("UNPUBLISHED", "Unpublished"),
    )
    VISIBILITY_LEVELS = (
        ("PUBLIC", "Public"),
        ("RESTRICTED", "Restricted"),
        ("PRIVATE", "Private"),
    )
    VISIBILITY_SECTIONS = (
        "startup_overview",
        "problem_solution",
        "products",
        "team",
        "traction",
        "funding",
        "allocations",
        "milestones",
        "documents",
    )

    startup = models.OneToOneField(
        Startup,
        on_delete=models.CASCADE,
        related_name="fundraising_profile",
    )
    tagline = models.CharField(max_length=255, blank=True)
    logo = models.ImageField(
        upload_to="fundraising/logos/",
        blank=True,
        null=True,
        validators=[validate_logo],
    )
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=100, blank=True)
    business_models = models.JSONField(default=list, blank=True)
    founding_year = models.PositiveSmallIntegerField(blank=True, null=True)
    stage = models.CharField(max_length=20, choices=STAGES, blank=True)
    description = models.TextField(blank=True)
    problem_statement = models.TextField(blank=True)
    proposed_solution = models.TextField(blank=True)
    target_audience = models.TextField(blank=True)
    usp = models.TextField(blank=True)
    competitors = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default="DRAFT")
    profile_slug = models.SlugField(max_length=220, unique=True, blank=True, null=True)
    section_visibility = models.JSONField(
        default=default_section_visibility,
        blank=True,
    )
    submitted_at = models.DateTimeField(blank=True, null=True)
    approved_at = models.DateTimeField(blank=True, null=True)
    published_at = models.DateTimeField(blank=True, null=True)
    last_reviewed_at = models.DateTimeField(blank=True, null=True)
    administrator_feedback = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.startup.name} Fundraising Profile"


class FundraisingTeamMember(models.Model):
    profile = models.ForeignKey(
        FundraisingProfile,
        on_delete=models.CASCADE,
        related_name="team_members",
    )
    full_name = models.CharField(max_length=200)
    designation = models.CharField(max_length=200)
    profile_picture = models.ImageField(
        upload_to="fundraising/team/",
        blank=True,
        null=True,
        validators=[validate_image],
    )
    skills = models.TextField(blank=True)
    previous_experience = models.TextField(blank=True)
    linkedin_url = models.URLField(blank=True)
    public_consent = models.BooleanField(default=False)

    def __str__(self):
        return self.full_name


class ProductShowcase(models.Model):
    profile = models.ForeignKey(
        FundraisingProfile,
        on_delete=models.CASCADE,
        related_name="products",
    )
    product_name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    development_stage = models.CharField(max_length=100, blank=True)
    technologies_used = models.TextField(blank=True)
    product_url = models.URLField(blank=True)
    screenshots = models.ImageField(
        upload_to="fundraising/products/",
        blank=True,
        null=True,
        validators=[validate_image],
    )
    demo_video_url = models.URLField(blank=True)

    def __str__(self):
        return self.product_name


class StartupAchievement(models.Model):
    profile = models.ForeignKey(
        FundraisingProfile,
        on_delete=models.CASCADE,
        related_name="achievements",
    )
    customers_users = models.PositiveIntegerField(blank=True, null=True)
    paying_customers = models.PositiveIntegerField(blank=True, null=True)
    monthly_active_users = models.PositiveIntegerField(blank=True, null=True)
    revenue = models.DecimalField(
        max_digits=14, decimal_places=2, blank=True, null=True
    )
    monthly_growth_rate = models.DecimalField(
        max_digits=6, decimal_places=2, blank=True, null=True
    )
    downloads = models.PositiveIntegerField(blank=True, null=True)
    partnerships = models.TextField(blank=True)
    awards = models.TextField(blank=True)
    previous_achievements = models.TextField(blank=True)
    previous_funding = models.DecimalField(
        max_digits=14, decimal_places=2, blank=True, null=True
    )


class FundraisingDocument(models.Model):
    VISIBILITY = (
        ("PUBLIC", "Public"),
        ("RESTRICTED", "Restricted"),
        ("PRIVATE", "Private"),
    )
    DOCUMENT_TYPES = (
        ("PITCH_DECK", "Pitch deck"),
        ("BUSINESS_PLAN", "Business plan"),
        ("FINANCIAL_PROJECTIONS", "Financial projections"),
        ("MARKET_RESEARCH", "Market research"),
        ("CERTIFICATE", "Certificate"),
        ("OTHER", "Other"),
    )

    profile = models.ForeignKey(
        FundraisingProfile,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    title = models.CharField(max_length=200)
    document_type = models.CharField(max_length=30, choices=DOCUMENT_TYPES)
    file = models.FileField(
        upload_to="fundraising/documents/",
        storage=PrivateFundraisingStorage(),
        validators=[validate_document],
    )
    visibility = models.CharField(
        max_length=20,
        choices=VISIBILITY,
        default="PRIVATE",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)


class ProfileReview(models.Model):
    DECISIONS = (
        ("UNDER_REVIEW", "Under Review"),
        ("APPROVED", "Approved"),
        ("CHANGES_REQUESTED", "Changes Requested"),
        ("REJECTED", "Rejected"),
    )

    fundraising_profile = models.ForeignKey(
        FundraisingProfile,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="fundraising_profile_reviews",
    )
    decision = models.CharField(max_length=30, choices=DECISIONS)
    feedback = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reviewed_at", "-id"]


class FundingRequirement(models.Model):
    FUNDING_STAGES = (
        ("PRE_SEED", "Pre-seed"),
        ("SEED", "Seed"),
        ("SERIES_A", "Series A"),
        ("SERIES_B", "Series B"),
        ("SERIES_C", "Series C"),
        ("OTHER", "Other"),
    )
    FUNDING_TYPES = (
        ("EQUITY", "Equity funding"),
        ("DEBT", "Debt funding"),
        ("GRANT", "Grant"),
        ("CONVERTIBLE", "Convertible funding"),
        ("OTHER", "Other"),
    )
    FUNDRAISING_STATUSES = (
        ("PLANNING", "Planning to raise"),
        ("ACTIVE", "Actively raising"),
        ("PAUSED", "Temporarily paused"),
        ("COMPLETED", "Funding completed"),
    )
    PURPOSE_CATEGORIES = (
        ("PRODUCT", "Product development"),
        ("R_AND_D", "Research and development"),
        ("MARKETING", "Marketing and customer acquisition"),
        ("HIRING", "Hiring and team expansion"),
        ("INFRASTRUCTURE", "Infrastructure and technology"),
        ("EXPANSION", "Business expansion"),
        ("OPERATIONS", "Operations"),
        ("OTHER", "Other"),
    )

    fundraising_profile = models.ForeignKey(
        FundraisingProfile,
        on_delete=models.CASCADE,
        related_name="funding_requirements",
    )
    funding_stage = models.CharField(max_length=20, choices=FUNDING_STAGES, blank=True)
    funding_amount = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(0)],
    )
    currency = models.CharField(max_length=3, default="INR")
    funding_type = models.CharField(max_length=20, choices=FUNDING_TYPES, blank=True)
    fundraising_status = models.CharField(
        max_length=20, choices=FUNDRAISING_STATUSES, blank=True
    )
    fundraising_deadline = models.DateField(blank=True, null=True)
    previous_funding_received = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(0)],
    )
    current_valuation = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(0)],
    )
    funding_purpose = models.JSONField(default=list, blank=True)
    funding_description = models.TextField(blank=True)
    current_challenges = models.TextField(blank=True)
    expected_impact = models.TextField(blank=True)
    allocation_complete = models.BooleanField(default=False)
    utilization_timeline = models.CharField(max_length=200, blank=True)
    expected_growth = models.TextField(blank=True)
    expected_customer_increase = models.CharField(max_length=200, blank=True)
    planned_hiring = models.TextField(blank=True)
    additional_information = models.TextField(blank=True)
    is_draft = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        super().clean()
        if self.funding_amount is not None and self.funding_amount < 0:
            raise ValidationError({"funding_amount": "Funding amount cannot be negative."})
        if self.funding_amount is not None and self.pk:
            allocated = self.allocations.aggregate(
                total=models.Sum("amount")
            )["total"] or Decimal("0")
            if allocated > self.funding_amount:
                raise ValidationError(
                    {"funding_amount": "Funding amount cannot be less than allocations."}
                )
            if self.allocation_complete and allocated != self.funding_amount:
                raise ValidationError(
                    {"allocation_complete": "Allocations must equal the funding amount."}
                )
        if not self.is_draft and not self.funding_amount:
            raise ValidationError(
                {"funding_amount": "Enter a funding amount before publishing."}
            )

    def __str__(self):
        return f"{self.fundraising_profile.startup.name} {self.get_funding_stage_display()}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class FundingAllocation(models.Model):
    CATEGORIES = (
        ("PRODUCT", "Product development"),
        ("R_AND_D", "Research and development"),
        ("MARKETING", "Marketing"),
        ("HIRING", "Hiring"),
        ("INFRASTRUCTURE", "Infrastructure and technology"),
        ("EXPANSION", "Business expansion"),
        ("OPERATIONS", "Operations"),
        ("OTHER", "Other"),
    )

    funding_requirement = models.ForeignKey(
        FundingRequirement,
        on_delete=models.CASCADE,
        related_name="allocations",
    )
    category = models.CharField(max_length=20, choices=CATEGORIES)
    custom_category = models.CharField(max_length=120, blank=True)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="funding_allocation_amount_positive",
            )
        ]

    def clean(self):
        super().clean()
        if self.amount is None or self.amount <= 0:
            raise ValidationError({"amount": "Allocation amount must be positive."})
        if self.category == "OTHER" and not self.custom_category.strip():
            raise ValidationError(
                {"custom_category": "Provide a category name for Other."}
            )
        if self.funding_requirement_id:
            requirement = self.funding_requirement
            if requirement.funding_amount is None:
                raise ValidationError(
                    {"amount": "Set a funding amount before creating allocations."}
                )
            total = requirement.allocations.exclude(pk=self.pk).aggregate(
                total=models.Sum("amount")
            )["total"] or Decimal("0")
            total += self.amount
            if total > requirement.funding_amount:
                raise ValidationError(
                    {"amount": "Total allocations cannot exceed the funding amount."}
                )
            if requirement.allocation_complete and total != requirement.funding_amount:
                raise ValidationError(
                    {"amount": "Completed allocations must equal the funding amount."}
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def percentage(self):
        amount = self.funding_requirement.funding_amount
        if not amount:
            return Decimal("0.00")
        return (self.amount * Decimal("100") / amount).quantize(Decimal("0.01"))


class FundingMilestone(models.Model):
    funding_requirement = models.ForeignKey(
        FundingRequirement,
        on_delete=models.CASCADE,
        related_name="milestones",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    expected_completion_date = models.DateField(blank=True, null=True)
    estimated_budget = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(0)],
    )
    expected_outcome = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["expected_completion_date", "id"]
