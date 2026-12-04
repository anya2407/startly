from django.contrib import admin

from .models import (
    ApplicationStatusHistory,
    Notification,
    ProfileBookmark,
    ProfileEngagement,
)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "category", "title", "read_at", "email_status", "created_at")
    list_filter = ("category", "email_status", "read_at")
    search_fields = ("recipient__username", "title", "message")


@admin.register(ApplicationStatusHistory)
class ApplicationStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("application", "status", "changed_by", "changed_at")
    list_filter = ("status", "changed_at")


@admin.register(ProfileEngagement)
class ProfileEngagementAdmin(admin.ModelAdmin):
    list_display = ("event_type", "student_profile", "startup_profile", "visitor", "occurred_at")
    list_filter = ("event_type", "occurred_at")


@admin.register(ProfileBookmark)
class ProfileBookmarkAdmin(admin.ModelAdmin):
    list_display = ("owner", "student_profile", "startup_profile", "created_at")
    search_fields = ("owner__username", "student_profile__user__username", "startup_profile__name")
