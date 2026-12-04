import os
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.deconstruct import deconstructible

from fundraising.models import FundraisingProfile
from fundraising.models import validate_image

def validate_verification_document(file):
    extension = os.path.splitext(file.name)[1].lower()
    if extension not in {".pdf", ".doc", ".docx", ".jpg", ".jpeg", ".png"}:
        raise ValidationError("Upload a PDF, DOC, DOCX, JPG, or PNG document.")
    if file.size > 10 * 1024 * 1024:
        raise ValidationError("Verification documents cannot exceed 10 MB.")


if settings.USE_SUPABASE_STORAGE:
    from storages.backends.s3 import S3Storage

    @deconstructible
    class PrivateInvestorStorage(S3Storage):
        def __init__(self):
            options = dict(settings.STORAGES["default"]["OPTIONS"])
            options["location"] = "_private_investor_documents"
            super().__init__(**options)
else:
    @deconstructible
    class PrivateInvestorStorage(FileSystemStorage):
        def __init__(self):
            private_location = os.path.join(
                str(settings.PRIVATE_MEDIA_ROOT), "_private_investor_documents"
            )
            super().__init__(location=private_location)
            self.base_url = None


class InvestorProfile(models.Model):
    CATEGORIES = (
        ("INDIVIDUAL", "Individual"),
        ("ORGANIZATION", "Organization"),
    )
    INVESTOR_TYPES = (
        ("ANGEL", "Angel Investor"),
        ("VC", "Venture Capital"),
        ("INCUBATOR", "Incubator"),
        ("ACCELERATOR", "Accelerator"),
        ("CORPORATE", "Corporate Investor"),
        ("UNIVERSITY", "University or Institution"),
        ("OTHER", "Other"),
    )
    VISIBILITIES = (
        ("PUBLIC", "Public"),
        ("PRIVATE", "Private"),
    )
    VERIFICATION_STATUSES = (
        ("UNVERIFIED", "Not submitted"),
        ("IN_REVIEW", "In review"),
        ("CHANGES_REQUESTED", "Changes requested"),
        ("VERIFIED", "Verified"),
        ("REJECTED", "Rejected"),
    )
    ACCOUNT_STATUSES = (
        ("ACTIVE", "Active"),
        ("SUSPENDED", "Suspended"),
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="investor_profile",
    )
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    investor_type = models.CharField(max_length=20, choices=INVESTOR_TYPES)
    full_name = models.CharField(max_length=200)
    organization_name = models.CharField(max_length=200, blank=True)
    designation = models.CharField(max_length=150, blank=True)
    contact_number = models.CharField(max_length=30, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=100, blank=True)
    website = models.URLField(blank=True)
    linkedin_url = models.URLField(blank=True)
    short_description = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    profile_picture = models.ImageField(
        upload_to="investors/profile-pictures/",
        blank=True,
        null=True,
        validators=[validate_image],
    )
    visibility = models.CharField(
        max_length=10, choices=VISIBILITIES, default="PRIVATE"
    )
    verification_status = models.CharField(
        max_length=20, choices=VERIFICATION_STATUSES, default="UNVERIFIED"
    )
    verification_submitted_at = models.DateTimeField(blank=True, null=True)
    verification_reviewed_at = models.DateTimeField(blank=True, null=True)
    verification_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="investor_verifications_reviewed",
        blank=True,
        null=True,
    )
    verification_feedback = models.TextField(blank=True)
    account_status = models.CharField(
        max_length=10, choices=ACCOUNT_STATUSES, default="ACTIVE"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.organization_name or self.full_name


class InvestmentPreferences(models.Model):
    investor = models.OneToOneField(
        InvestorProfile, on_delete=models.CASCADE, related_name="preferences"
    )
    industries = models.JSONField(default=list, blank=True)
    stages = models.JSONField(default=list, blank=True)
    funding_types = models.JSONField(default=list, blank=True)
    business_models = models.JSONField(default=list, blank=True)
    countries = models.JSONField(default=list, blank=True)
    regions = models.JSONField(default=list, blank=True)
    cities = models.JSONField(default=list, blank=True)
    open_to_international = models.BooleanField(default=False)
    notes = models.TextField(blank=True)


class InvestmentCapacity(models.Model):
    investor = models.OneToOneField(
        InvestorProfile, on_delete=models.CASCADE, related_name="capacity"
    )
    minimum_amount = models.DecimalField(
        max_digits=14, decimal_places=2, blank=True, null=True,
        validators=[MinValueValidator(0)],
    )
    maximum_amount = models.DecimalField(
        max_digits=14, decimal_places=2, blank=True, null=True,
        validators=[MinValueValidator(0)],
    )
    typical_amount = models.DecimalField(
        max_digits=14, decimal_places=2, blank=True, null=True,
        validators=[MinValueValidator(0)],
    )
    currency = models.CharField(max_length=3, default="USD")
    annual_investment_count = models.PositiveSmallIntegerField(blank=True, null=True)
    strict_investment_range = models.BooleanField(default=False)
    display_on_profile = models.BooleanField(default=False)


class InvestorPortfolioEntry(models.Model):
    VISIBILITIES = (
        ("PUBLIC", "Public"),
        ("PRIVATE", "Private"),
    )

    investor = models.ForeignKey(
        InvestorProfile, on_delete=models.CASCADE, related_name="portfolio"
    )
    company_name = models.CharField(max_length=200)
    industry = models.CharField(max_length=150, blank=True)
    stage = models.CharField(max_length=100, blank=True)
    investment_year = models.PositiveSmallIntegerField(blank=True, null=True)
    website = models.URLField(blank=True)
    description = models.TextField(blank=True)
    visibility = models.CharField(
        max_length=10, choices=VISIBILITIES, default="PRIVATE"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-investment_year", "company_name"]


class InvestmentApproach(models.Model):
    investor = models.OneToOneField(
        InvestorProfile, on_delete=models.CASCADE, related_name="approach"
    )
    philosophy = models.TextField(blank=True)
    value_add = models.TextField(blank=True)
    decision_process = models.TextField(blank=True)
    typical_timeline = models.CharField(max_length=150, blank=True)
    involvement = models.TextField(blank=True)


class InvestorVerificationDocument(models.Model):
    DOCUMENT_TYPES = (
        ("IDENTITY", "Identity document"),
        ("ORGANIZATION", "Organization registration"),
        ("ACCREDITATION", "Accreditation or proof of funds"),
        ("OTHER", "Other"),
    )

    investor = models.ForeignKey(
        InvestorProfile, on_delete=models.CASCADE, related_name="verification_documents"
    )
    title = models.CharField(max_length=200)
    document_type = models.CharField(max_length=20, choices=DOCUMENT_TYPES)
    file = models.FileField(
        upload_to="investors/verification/",
        storage=PrivateInvestorStorage(),
        validators=[validate_verification_document],
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at", "-id"]


class InvestorVerificationReview(models.Model):
    DECISIONS = (
        ("IN_REVIEW", "In review"),
        ("CHANGES_REQUESTED", "Changes requested"),
        ("VERIFIED", "Verified"),
        ("REJECTED", "Rejected"),
        ("SUSPENDED", "Suspended"),
    )

    investor = models.ForeignKey(
        InvestorProfile, on_delete=models.CASCADE, related_name="verification_history"
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="investor_verification_reviews",
    )
    decision = models.CharField(
        max_length=20, choices=DECISIONS
    )
    feedback = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reviewed_at", "-id"]


class InvestorShortlistItem(models.Model):
    investor = models.ForeignKey(
        InvestorProfile, on_delete=models.CASCADE, related_name="shortlisted_startups"
    )
    fundraising_profile = models.ForeignKey(
        FundraisingProfile, on_delete=models.CASCADE, related_name="investor_shortlists"
    )
    private_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["investor", "fundraising_profile"],
                name="unique_investor_shortlisted_profile",
            )
        ]


class InvestorStartupVisit(models.Model):
    investor = models.ForeignKey(
        InvestorProfile, on_delete=models.CASCADE, related_name="startup_visits"
    )
    fundraising_profile = models.ForeignKey(
        FundraisingProfile, on_delete=models.CASCADE, related_name="investor_visits"
    )
    visited_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-visited_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["investor", "fundraising_profile"],
                name="unique_investor_startup_visit",
            )
        ]


class InvestmentInterestRequest(models.Model):
    INVESTMENT_TYPES = (
        ("EQUITY", "Equity"),
        ("DEBT", "Debt"),
        ("OTHER", "Other"),
    )
    STATUSES = (
        ("PENDING", "Pending"),
        ("MORE_INFO_REQUESTED", "More information requested"),
        ("ACCEPTED", "Accepted"),
        ("REJECTED", "Rejected"),
    )

    investor = models.ForeignKey(
        InvestorProfile,
        on_delete=models.CASCADE,
        related_name="interest_requests",
    )
    funding_requirement = models.ForeignKey(
        "fundraising.FundingRequirement",
        on_delete=models.CASCADE,
        related_name="investor_interest_requests",
    )
    investment_amount = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    currency = models.CharField(max_length=3)
    investment_type = models.CharField(max_length=10, choices=INVESTMENT_TYPES)
    message = models.TextField(max_length=2000)
    status = models.CharField(max_length=24, choices=STATUSES, default="PENDING")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["investor", "funding_requirement"],
                name="unique_investor_funding_interest",
            ),
            models.CheckConstraint(
                condition=models.Q(investment_amount__gt=0),
                name="investment_interest_amount_positive",
            ),
        ]

    def __str__(self):
        return (
            f"{self.investor} interest in "
            f"{self.funding_requirement.fundraising_profile.startup.name}"
        )


class InvestmentInterestHistory(models.Model):
    interest_request = models.ForeignKey(
        InvestmentInterestRequest,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    status = models.CharField(
        max_length=24,
        choices=InvestmentInterestRequest.STATUSES,
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="investment_interest_status_changes",
    )
    note = models.TextField(max_length=2000, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["changed_at", "id"]

    def __str__(self):
        return f"Interest {self.interest_request_id}: {self.status}"
