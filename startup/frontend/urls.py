from django.urls import path
from . import views

urlpatterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("register/", views.RegisterView.as_view(), name="register"),
    path("", views.HomeView.as_view(), name="home"),
    path("student/", views.StudentDashboardView.as_view(), name="student-dashboard"),
    path("profile/", views.ProfilePageView.as_view(), name="my-profile"),
    path("notifications/", views.NotificationsPageView.as_view(), name="notifications-page"),
    path("analytics/", views.AnalyticsPageView.as_view(), name="analytics-page"),
    path(
        "profile-engagement/",
        views.ProfileEngagementPageView.as_view(),
        name="profile-engagement-page",
    ),
    path(
        "bookmarked-profiles/",
        views.BookmarkedProfilesPageView.as_view(),
        name="bookmarked-profiles-page",
    ),
    path(
        "students/",
        views.StudentDirectoryView.as_view(),
        name="student-directory"
    ),
    path(
        "students/<int:student_id>/",
        views.StudentProfileView.as_view(),
        name="student-profile"
    ),
    path("startups/", views.StartupListView.as_view(), name="startup-list"),
    path("startups/<int:startup_id>/", views.StartupDetailView.as_view(), name="startup-detail"),
    path("jobs/", views.JobListView.as_view(), name="job-list"),
    path("jobs/<int:job_id>/", views.JobDetailView.as_view(), name="job-detail"),
    path("startup-dashboard/", views.StartupDashboardView.as_view(), name="startup-dashboard"),
    path(
        "investor-dashboard/",
        views.InvestorDashboardView.as_view(),
        name="investor-dashboard",
    ),
    path(
        "startup/<int:startup_id>/applications/",
        views.StartupApplicationsView.as_view(),
        name="startup-applications",
    ),
    path(
        "startup/investor-requests/",
        views.StartupInvestmentInterestRequestsPageView.as_view(),
        name="startup-investor-requests",
    ),
    path(
        "startup/<int:startup_id>/jobs/<int:job_id>/",
        views.StartupJobDetailView.as_view(),
        name="startup-job-detail",
    ),
    path(
        "fundraising-profile/",
        views.FundraisingProfileView.as_view(),
        name="fundraising-profile",
    ),
    path(
        "funding-requirements/",
        views.FundingRequirementsView.as_view(),
        name="funding-requirements",
    ),
    path(
        "fundraising-publishing/",
        views.FundraisingPublishingView.as_view(),
        name="fundraising-publishing",
    ),
    path(
        "fundraising/<slug:profile_slug>/",
        views.PublicFundraisingProfilePageView.as_view(),
        name="public-fundraising-profile-page",
    ),
    path(
        "investors/<uuid:public_id>/",
        views.InvestorPublicProfilePageView.as_view(),
        name="public-investor-profile-page",
    ),
]
