from django.test import TestCase
from django.contrib.auth.models import User

from student.models import Student
from startups.models import JobOpening, Startup
from fundraising.models import FundraisingProfile
from investors.models import InvestorProfile

class StartupRegistrationTests(TestCase):
    def test_registration_form_uses_minimal_role_details(self):
        response = self.client.get("/register/")

        self.assertContains(response, 'name="full_name"')
        self.assertNotContains(response, 'name="confirm_password"')
        self.assertEqual(response.content.decode().count('id="startup_name"'), 1)

    def test_startup_registration_opens_startup_dashboard(self):
        response = self.client.post(
            "/register/",
            {
                "account_type": "startup",
                "username": "new-startup",
                "password": "A-strong-test-password-42",
                "confirm_password": "A-strong-test-password-42",
                "email": "startup@example.com",
                "startup_name": "New Startup",
                "description": "A startup profile",
            }
        )

        self.assertRedirects(
            response,
            "/startup-dashboard/",
            fetch_redirect_response=False
        )
        user = User.objects.get(username="new-startup")
        self.assertEqual(
            self.client.session.get("_auth_user_id"),
            str(user.pk)
        )
        self.assertEqual(user.email, "startup@example.com")

    def test_startup_registration_needs_only_a_startup_name(self):
        response = self.client.post(
            "/register/",
            {
                "account_type": "startup",
                "username": "minimal-startup",
                "password": "simple-password",
                "startup_name": "Minimal Startup",
            },
        )

        self.assertRedirects(
            response,
            "/startup-dashboard/",
            fetch_redirect_response=False,
        )

    def test_startup_can_open_directory_and_cannot_open_student_browse_pages(self):
        startup_user = User.objects.create_user(username="directory-startup")
        Startup.objects.create(
            owner=startup_user,
            name="Directory Startup",
            description="Hiring"
        )
        self.client.force_login(startup_user)

        self.assertEqual(self.client.get("/students/").status_code, 200)
        dashboard = self.client.get("/startup-dashboard/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(
            dashboard,
            'href="/startup-dashboard/#job-opening-form"'
        )
        self.assertContains(dashboard, "Post a job")
        self.assertContains(dashboard, "Publish job")
        self.assertContains(dashboard, "job-required-skill-options")
        self.assertContains(dashboard, 'name="duration"')
        self.assertContains(dashboard, 'name="requirements"')
        self.assertContains(dashboard, 'class="btn btn-secondary"')
        for path in ("/startups/", "/jobs/"):
            with self.subTest(path=path):
                self.assertRedirects(
                    self.client.get(path),
                    "/students/",
                    fetch_redirect_response=False
                )

    def test_startup_owner_can_open_job_details_and_applicants(self):
        startup_user = User.objects.create_user(username="job-detail-startup")
        startup = Startup.objects.create(
            owner=startup_user,
            name="Job Detail Startup",
            description="Hiring",
        )
        job = JobOpening.objects.create(
            startup=startup,
            title="Product Designer",
            description="Design useful products",
            employment_type="Full-time",
        )
        self.client.force_login(startup_user)

        response = self.client.get(
            f"/startup/{startup.id}/jobs/{job.id}/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "JOB DETAILS &amp; APPLICANTS")
        self.assertContains(response, "startup-job-detail")

    def test_startup_owner_can_open_investor_requests_inbox(self):
        startup_user = User.objects.create_user(username="interest-inbox-startup")
        Startup.objects.create(
            owner=startup_user,
            name="Interest Inbox Startup",
            description="A startup",
        )
        self.client.force_login(startup_user)

        response = self.client.get("/startup/investor-requests/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Investor requests")
        self.assertContains(response, "Request more information")
        self.assertContains(response, 'href="/startup/investor-requests/"')
        self.assertContains(response, 'aria-current="page"')
        self.assertNotContains(response, "Equity impact")
        self.assertNotContains(response, "Assumes the current valuation is pre-money")
        self.assertNotContains(response, "data-request-note")

    def test_startup_account_can_view_student_profile(self):
        student_user = User.objects.create_user(username="profile-student")
        student = Student.objects.create(
            user=student_user,
            college="College",
            course="Engineering",
            year=2
        )
        startup_user = User.objects.create_user(username="profile-startup")
        Startup.objects.create(
            owner=startup_user,
            name="Profile Startup",
            description="Hiring"
        )
        self.client.force_login(startup_user)

        response = self.client.get(f"/students/{student.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "STUDENT PROFILE")

    def test_funding_requirements_page_requires_startup_fundraising_profile(self):
        startup_user = User.objects.create_user(username="funding-page-startup")
        startup = Startup.objects.create(
            owner=startup_user,
            name="Funding Page Startup",
            description="A startup",
        )
        self.client.force_login(startup_user)
        self.assertRedirects(
            self.client.get("/funding-requirements/"),
            "/fundraising-profile/",
            fetch_redirect_response=False,
        )

        FundraisingProfile.objects.create(startup=startup)
        response = self.client.get("/funding-requirements/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Funding allocation")
        self.assertContains(response, "Expected milestones")
        self.assertNotContains(response, "+ New funding requirement")
        publishing = self.client.get("/fundraising-publishing/")
        self.assertEqual(publishing.status_code, 200)
        self.assertContains(publishing, "Publish Profile")
        self.assertNotContains(publishing, "Submit for Review")
        self.assertNotContains(publishing, "Copy Profile Link")
        self.assertContains(publishing, "Visibility settings")

    def test_public_profile_page_is_only_available_after_publication(self):
        startup_user = User.objects.create_user(username="public-page-startup")
        startup = Startup.objects.create(
            owner=startup_user,
            name="Public Page Startup",
            description="A startup",
        )
        profile = FundraisingProfile.objects.create(startup=startup)
        profile.profile_slug = "public-page-startup"
        profile.status = "DRAFT"
        profile.save(update_fields=["profile_slug", "status"])
        self.assertEqual(
            self.client.get("/fundraising/public-page-startup/").status_code,
            404,
        )
        profile.status = "PUBLISHED"
        profile.save(update_fields=["status"])
        response = self.client.get("/fundraising/public-page-startup/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Loading published startup profile")
        self.assertContains(response, "Submit interest")

    def test_fundraising_review_dashboard_is_removed(self):
        non_staff = User.objects.create_user(username="not-a-reviewer")
        self.client.force_login(non_staff)
        self.assertEqual(
            self.client.get("/fundraising-review-dashboard/").status_code,
            404,
        )

        reviewer = User.objects.create_superuser(
            username="fundraising-reviewer",
            email="reviewer@example.com",
            password="test-password",
        )
        self.client.force_login(reviewer)
        self.assertEqual(
            self.client.get("/fundraising-review-dashboard/").status_code,
            404,
        )


class RoleProfilePageTests(TestCase):
    def test_dashboard_welcome_and_profile_pages_for_each_role(self):
        student_user = User.objects.create_user(
            username="ui-student",
            first_name="Sam",
            last_name="Student",
        )
        Student.objects.create(
            user=student_user,
            college="College",
            course="Engineering",
            year=2,
        )
        startup_user = User.objects.create_user(username="ui-startup")
        Startup.objects.create(
            owner=startup_user,
            name="UI Startup",
            description="A startup",
        )
        investor_user = User.objects.create_user(username="ui-investor")
        InvestorProfile.objects.create(
            user=investor_user,
            category="INDIVIDUAL",
            investor_type="ANGEL",
            full_name="Ira Investor",
        )

        cases = (
            (student_user, "/student/", "Welcome, Sam Student!", "Edit your profile"),
            (startup_user, "/startup-dashboard/", "Welcome, UI Startup!", "Edit Profile"),
            (investor_user, "/investor-dashboard/", "Welcome, Ira Investor!", "Edit Profile"),
        )
        for user, dashboard_url, welcome, profile_marker in cases:
            with self.subTest(role=user.username):
                self.client.force_login(user)
                dashboard = self.client.get(dashboard_url)
                profile = self.client.get("/profile/")
                self.assertEqual(dashboard.status_code, 200)
                self.assertContains(dashboard, welcome)
                self.assertNotContains(dashboard, 'href="/profile-engagement/"')
                self.assertNotContains(dashboard, "weather")
                self.assertContains(dashboard, 'class="topbar-profile')
                self.assertNotContains(dashboard, "topbar-profile is-active")
                self.assertEqual(
                    dashboard.content.count(b'href="/profile/"'),
                    1,
                )
                for dashboard_profile_link in (
                    "View startup profile",
                    "View investor profile",
                ):
                    self.assertNotContains(dashboard, dashboard_profile_link)
                self.assertEqual(profile.status_code, 200)
                self.assertContains(profile, profile_marker)
                self.assertContains(profile, 'class="topbar-profile is-active"')
                self.assertEqual(self.client.get("/notifications/").status_code, 200)
                self.assertEqual(self.client.get("/analytics/").status_code, 200)
                bookmarks = self.client.get("/bookmarked-profiles/")
                self.assertEqual(
                    bookmarks.status_code,
                    404 if user == investor_user else 200,
                )
                engagement = self.client.get("/profile-engagement/")
                self.assertEqual(
                    engagement.status_code,
                    404 if user == investor_user else 200,
                )
                if user == startup_user:
                    student_page = self.client.get(
                        f"/students/{Student.objects.get(user=student_user).id}/"
                    )
                    self.assertContains(student_page, "Match")
                    self.assertContains(student_page, "Bookmark")
                    for stage in (
                        "Idea stage",
                        "MVP stage",
                        "Early-stage startup",
                        "Growth stage",
                    ):
                        self.assertContains(profile, stage)
                elif user == student_user:
                    startup = Startup.objects.get(owner=startup_user)
                    startup_page = self.client.get(f"/startups/{startup.id}/")
                    self.assertContains(startup_page, "Bookmark")

    def test_investor_profile_page_has_no_verification_ui(self):
        user = User.objects.create_user(username="concise-investor")
        InvestorProfile.objects.create(
            user=user,
            category="INDIVIDUAL",
            investor_type="ANGEL",
            full_name="Concise Investor",
        )
        self.client.force_login(user)

        response = self.client.get("/profile/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Investment interests and capacity")
        self.assertNotContains(response, "Verification status")
        self.assertNotContains(response, "Submit for verification")
        self.assertNotContains(response, "Typical investment")
        self.assertNotContains(response, "Contact number")
        self.assertNotContains(response, "Preferred locations")
        self.assertNotContains(response, "investor-preferred-locations")

    def test_investor_discovery_cards_link_to_profiles_and_use_compact_shortlist_action(self):
        user = User.objects.create_user(username="investor-discovery-cards")
        InvestorProfile.objects.create(
            user=user,
            category="INDIVIDUAL",
            investor_type="ANGEL",
            full_name="Discovery Investor",
        )
        self.client.force_login(user)

        response = self.client.get("/investor-dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "investor-startup-card-link")
        self.assertContains(response, "startup.public_profile_url")
        self.assertContains(response, "<strong>Location:</strong>")
        self.assertContains(response, "<strong>About:</strong>")
        self.assertContains(response, "investor-startup-stage-badge")
        self.assertContains(response, 'MVP: "MVP"')
        self.assertNotContains(response, "<strong>Stage:</strong>")
        self.assertContains(response, "Add to shortlist")
        self.assertContains(response, "btn-small")
        self.assertNotContains(response, "match.score")
        self.assertNotContains(response, "% match")
        self.assertNotContains(response, "profile_completeness")
        self.assertNotContains(response, "View profile")
        self.assertNotContains(response, "Private note")
        self.assertNotContains(response, "save-note")

    def test_startup_application_review_includes_job_match_action(self):
        owner = User.objects.create_user(username="application-review-startup")
        startup = Startup.objects.create(owner=owner, name="Review Startup")
        self.client.force_login(owner)

        response = self.client.get(f"/startup/{startup.id}/applications/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "data-application-match")
        self.assertContains(response, "application.job")
        self.assertContains(response, "application.student")
        self.assertContains(response, "/api/startups/jobs/")

    def test_discovery_filter_panels_are_centered(self):
        owner = User.objects.create_user(username="discovery-layout-startup")
        Startup.objects.create(owner=owner, name="Discovery Startup")
        self.client.force_login(owner)

        student_directory = self.client.get("/students/")
        self.assertContains(student_directory, "discovery-filter-panel")
        self.assertContains(student_directory, "Search students")

        student_user = User.objects.create_user(username="discovery-layout-student")
        Student.objects.create(
            user=student_user,
            college="College",
            course="Engineering",
            year=2,
        )
        self.client.force_login(student_user)
        startup_directory = self.client.get("/startups/")
        self.assertContains(startup_directory, "discovery-filter-panel")
        self.assertContains(startup_directory, "Search startups")
