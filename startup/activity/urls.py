from django.urls import path

from . import views


urlpatterns = [
    path("notifications/", views.NotificationsView.as_view(), name="notifications"),
    path(
        "notifications/<int:notification_id>/",
        views.NotificationDetailView.as_view(),
        name="notification-detail",
    ),
    path(
        "notifications/mark-all-read/",
        views.MarkAllNotificationsReadView.as_view(),
        name="mark-all-notifications-read",
    ),
    path("engagement/track/", views.ProfileEngagementTrackView.as_view(), name="track-engagement"),
    path(
        "students/<int:student_id>/resume/",
        views.StudentResumeOpenView.as_view(),
        name="student-resume-open",
    ),
    path(
        "applications/<int:application_id>/withdraw/",
        views.StudentApplicationWithdrawView.as_view(),
        name="student-application-withdraw",
    ),
    path("bookmarks/", views.BookmarkListView.as_view(), name="profile-bookmarks"),
    path(
        "bookmarks/<str:profile_type>/<int:profile_id>/",
        views.BookmarkDetailView.as_view(),
        name="profile-bookmark-detail",
    ),
    path("analytics/", views.PlatformAnalyticsView.as_view(), name="platform-analytics"),
    path(
        "profile-engagement/",
        views.ProfileEngagementAnalyticsView.as_view(),
        name="profile-engagement-analytics",
    ),
]
