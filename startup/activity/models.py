from django.conf import settings
from django.db import models
from django.db.models import Q


class Notification(models.Model):
    EMAIL_STATUSES = (
        ("PENDING", "Pending"),
        ("SENT", "Sent"),
        ("FAILED", "Failed"),
        ("SKIPPED", "Skipped"),
    )

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="startly_notifications",
    )
    category = models.CharField(max_length=30)
    title = models.CharField(max_length=140)
    message = models.TextField()
    url = models.CharField(max_length=500, blank=True)
    event_key = models.CharField(max_length=255, unique=True, null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    email_status = models.CharField(
        max_length=10,
        choices=EMAIL_STATUSES,
        default="SKIPPED",
    )
    email_sent_at = models.DateTimeField(null=True, blank=True)
    email_error = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["recipient", "-created_at"]),
            models.Index(fields=["recipient", "read_at"]),
        ]

    def __str__(self):
        return f"{self.recipient_id}: {self.title}"


class ApplicationStatusHistory(models.Model):
    application = models.ForeignKey(
        "startups.JobApplication",
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    status = models.CharField(
        max_length=20,
        choices=(
            ("PENDING", "Submitted"),
            ("VIEWED", "Viewed"),
            ("UNDER_REVIEW", "Under review"),
            ("SHORTLISTED", "Shortlisted"),
            ("ACCEPTED", "Accepted"),
            ("REJECTED", "Rejected"),
            ("WITHDRAWN", "Withdrawn"),
        ),
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="application_status_changes",
    )
    note = models.CharField(max_length=300, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["changed_at", "id"]

    def __str__(self):
        return f"Application {self.application_id}: {self.status}"


class ProfileEngagement(models.Model):
    EVENT_TYPES = (
        ("PROFILE_VIEW", "Profile view"),
        ("GITHUB_CLICK", "GitHub click"),
        ("LINKEDIN_CLICK", "LinkedIn click"),
        ("RESUME_OPEN", "Resume open"),
        ("WEBSITE_CLICK", "Website click"),
    )

    student_profile = models.ForeignKey(
        "student.Student",
        on_delete=models.CASCADE,
        related_name="engagement_events",
        null=True,
        blank=True,
    )
    startup_profile = models.ForeignKey(
        "startups.Startup",
        on_delete=models.CASCADE,
        related_name="engagement_events",
        null=True,
        blank=True,
    )
    visitor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="profile_engagement_events",
        null=True,
        blank=True,
    )
    seed_key = models.CharField(max_length=100, unique=True, null=True, blank=True)
    event_type = models.CharField(max_length=20, choices=EVENT_TYPES)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(student_profile__isnull=False, startup_profile__isnull=True)
                    | Q(student_profile__isnull=True, startup_profile__isnull=False)
                ),
                name="exactly_one_engagement_profile",
            )
        ]
        indexes = [
            models.Index(fields=["student_profile", "event_type", "-occurred_at"]),
            models.Index(fields=["startup_profile", "event_type", "-occurred_at"]),
        ]

    def __str__(self):
        target = self.student_profile_id or self.startup_profile_id
        return f"{self.event_type} for profile {target}"


class ProfileBookmark(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile_bookmarks",
    )
    student_profile = models.ForeignKey(
        "student.Student",
        on_delete=models.CASCADE,
        related_name="bookmarks",
        null=True,
        blank=True,
    )
    startup_profile = models.ForeignKey(
        "startups.Startup",
        on_delete=models.CASCADE,
        related_name="bookmarks",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(student_profile__isnull=False, startup_profile__isnull=True)
                    | Q(student_profile__isnull=True, startup_profile__isnull=False)
                ),
                name="exactly_one_bookmarked_profile",
            ),
            models.UniqueConstraint(
                fields=["owner", "student_profile"],
                condition=Q(student_profile__isnull=False),
                name="unique_owner_student_bookmark",
            ),
            models.UniqueConstraint(
                fields=["owner", "startup_profile"],
                condition=Q(startup_profile__isnull=False),
                name="unique_owner_startup_bookmark",
            ),
        ]
