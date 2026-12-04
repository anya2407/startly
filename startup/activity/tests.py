from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from fundraising.models import FundraisingProfile
from investors.models import (
    InvestorProfile,
    InvestorShortlistItem,
    InvestorStartupVisit,
)
from startups.models import JobApplication, JobOpening, Startup
from student.models import Student

from .models import Notification, ProfileBookmark, ProfileEngagement


class ActivityApiTests(TestCase):
    def setUp(self):
        self.student_user = User.objects.create_user(
            username="activity-student",
            password="test-password",
            email="student@example.com",
        )
        self.student = Student.objects.create(
            user=self.student_user,
            college="City University",
            course="Computer Science",
            year=3,
            github_url="https://github.com/activity-student",
            linkedin_url="https://linkedin.com/in/activity-student",
        )
        self.startup_user = User.objects.create_user(
            username="activity-startup",
            password="test-password",
            email="startup@example.com",
        )
        self.startup = Startup.objects.create(
            owner=self.startup_user,
            name="Activity Labs",
            description="A sample company",
            website="https://activity.example.com",
        )
        self.investor_user = User.objects.create_user(
            username="activity-investor",
            password="test-password",
            email="investor@example.com",
        )
        self.investor = InvestorProfile.objects.create(
            user=self.investor_user,
            category="INDIVIDUAL",
            investor_type="ANGEL",
            full_name="Alex Investor",
        )
        self.client = APIClient()

    def test_profile_views_and_links_are_owner_scoped(self):
        self.client.force_authenticate(user=self.startup_user)
        view_response = self.client.get(f"/api/students/{self.student.id}/")
        click_response = self.client.post(
            "/api/activity/engagement/track/",
            {
                "profile_type": "student",
                "profile_id": self.student.id,
                "event_type": "GITHUB_CLICK",
            },
            format="json",
        )

        self.assertEqual(view_response.status_code, 200)
        self.assertEqual(click_response.status_code, 201)
        self.assertEqual(
            ProfileEngagement.objects.filter(
                student_profile=self.student,
                event_type="PROFILE_VIEW",
            ).count(),
            1,
        )

        self.client.force_authenticate(user=self.student_user)
        own_analytics = self.client.get("/api/activity/profile-engagement/")
        self.assertEqual(own_analytics.status_code, 200)
        self.assertEqual(own_analytics.data["total_views"], 1)
        self.assertEqual(own_analytics.data["unique_viewers"], 1)
        self.assertEqual(own_analytics.data["github_clicks"], 1)
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.student_user,
                category="PROFILE",
            ).count(),
            1,
        )

        other_student_user = User.objects.create_user(username="other-activity-student")
        Student.objects.create(
            user=other_student_user,
            college="Other College",
            course="Design",
            year=2,
        )
        self.client.force_authenticate(user=other_student_user)
        other_analytics = self.client.get("/api/activity/profile-engagement/")
        self.assertEqual(other_analytics.data["total_views"], 0)
        self.assertEqual(other_analytics.data["github_clicks"], 0)

    def test_startup_profile_views_and_interactions_are_tracked(self):
        self.client.force_authenticate(user=self.student_user)
        view_response = self.client.get(f"/api/startups/{self.startup.id}/")
        click_response = self.client.post(
            "/api/activity/engagement/track/",
            {
                "profile_type": "startup",
                "profile_id": self.startup.id,
                "event_type": "WEBSITE_CLICK",
            },
            format="json",
        )

        self.assertEqual(view_response.status_code, 200)
        self.assertEqual(click_response.status_code, 201)
        self.client.force_authenticate(user=self.startup_user)
        analytics = self.client.get("/api/activity/profile-engagement/")
        self.assertEqual(analytics.data["total_views"], 1)
        self.assertEqual(analytics.data["website_clicks"], 1)

    def test_notifications_are_private_and_can_be_marked_read(self):
        notification = Notification.objects.create(
            recipient=self.student_user,
            category="PLATFORM",
            title="Welcome",
            message="Welcome to Startly.",
        )
        self.client.force_authenticate(user=self.student_user)
        response = self.client.get("/api/activity/notifications/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["unread_count"], 1)

        self.client.force_authenticate(user=self.investor_user)
        self.assertEqual(
            self.client.patch(
                f"/api/activity/notifications/{notification.id}/"
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get("/api/activity/profile-engagement/").status_code,
            404,
        )

        self.client.force_authenticate(user=self.student_user)
        marked = self.client.patch(
            f"/api/activity/notifications/{notification.id}/"
        )
        self.assertEqual(marked.status_code, 200)
        self.assertIsNotNone(marked.data["read_at"])

    def test_analytics_are_role_specific_for_all_user_types(self):
        job = JobOpening.objects.create(
            startup=self.startup,
            title="Product Engineer",
            description="Build product features.",
            employment_type="Full-time",
        )
        JobApplication.objects.create(
            student=self.student,
            job=job,
            applicant_name="Activity Student",
            applicant_email="student@example.com",
        )
        fundraising_profile = FundraisingProfile.objects.create(
            startup=self.startup,
            profile_slug="activity-labs",
            status="PUBLISHED",
        )
        InvestorStartupVisit.objects.create(
            investor=self.investor,
            fundraising_profile=fundraising_profile,
        )
        InvestorShortlistItem.objects.create(
            investor=self.investor,
            fundraising_profile=fundraising_profile,
        )

        for user, expected_role in (
            (self.student_user, "student"),
            (self.startup_user, "startup"),
            (self.investor_user, "investor"),
        ):
            with self.subTest(role=expected_role):
                self.client.force_authenticate(user=user)
                response = self.client.get("/api/activity/analytics/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["role"], expected_role)
                self.assertTrue(response.data["metrics"])
                self.assertEqual(len(response.data["activity"]), 7)

    def test_profile_engagement_requires_a_student_or_startup_owner(self):
        self.client.force_authenticate(user=self.investor_user)

        response = self.client.get("/api/activity/profile-engagement/")

        self.assertEqual(response.status_code, 404)

    def test_bookmarks_persist_and_are_private_to_the_owner(self):
        bookmark_url = f"/api/activity/bookmarks/startup/{self.startup.id}/"
        self.client.force_authenticate(user=self.student_user)

        self.assertEqual(self.client.get(bookmark_url).data, {"bookmarked": False})
        created = self.client.post(bookmark_url)
        duplicate = self.client.post(bookmark_url)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(ProfileBookmark.objects.count(), 1)
        self.assertEqual(
            self.client.get("/api/activity/bookmarks/").data[0]["name"],
            "Activity Labs",
        )

        other_user = User.objects.create_user(username="other-bookmark-student")
        Student.objects.create(
            user=other_user,
            college="Other College",
            course="Design",
            year=2,
        )
        self.client.force_authenticate(user=other_user)
        self.assertEqual(self.client.get("/api/activity/bookmarks/").data, [])
        self.assertEqual(self.client.delete(bookmark_url).status_code, 204)
        self.assertEqual(ProfileBookmark.objects.count(), 1)

        self.client.force_authenticate(user=self.startup_user)
        student_bookmark_url = f"/api/activity/bookmarks/student/{self.student.id}/"
        self.assertEqual(self.client.post(student_bookmark_url).status_code, 201)
        self.assertEqual(
            self.client.get("/api/activity/bookmarks/").data[0]["name"],
            str(self.student),
        )

        self.client.force_authenticate(user=self.investor_user)
        self.assertEqual(self.client.get("/api/activity/bookmarks/").status_code, 403)
        self.assertEqual(self.client.post(bookmark_url).status_code, 403)
