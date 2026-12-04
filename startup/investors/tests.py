from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from activity.models import Notification
from fundraising.models import (
    FundingRequirement,
    FundraisingDocument,
    FundraisingProfile,
    ProductShowcase,
    StartupAchievement,
)
from student.models import Student
from startups.models import Startup
from .models import (
    InvestmentCapacity,
    InvestmentInterestHistory,
    InvestmentInterestRequest,
    InvestmentPreferences,
    InvestorProfile,
)


class InvestorRegistrationTests(TestCase):
    def investor_data(self, **overrides):
        data = {
            "account_type": "investor",
            "username": "new-investor",
            "password": "A-strong-test-password-42",
            "confirm_password": "A-strong-test-password-42",
            "first_name": "Ari",
            "last_name": "Investor",
            "email": "ari@example.com",
            "investor_category": "INDIVIDUAL",
            "investor_type": "ANGEL",
            "contact_number": "+1 555 0100",
            "city": "Austin",
            "country": "United States",
            "short_description": "Early-stage investor",
        }
        data.update(overrides)
        return data

    def test_investor_registration_creates_profile_and_starts_session(self):
        response = self.client.post("/register/", self.investor_data())

        self.assertRedirects(
            response, "/investor-dashboard/", fetch_redirect_response=False
        )
        user = User.objects.get(username="new-investor")
        self.assertEqual(self.client.session.get("_auth_user_id"), str(user.pk))
        self.assertTrue(user.check_password("A-strong-test-password-42"))
        profile = InvestorProfile.objects.get(user=user)
        self.assertEqual(profile.category, "INDIVIDUAL")
        self.assertEqual(profile.investor_type, "ANGEL")
        self.assertEqual(profile.full_name, "Ari Investor")

    def test_investor_registration_needs_no_optional_profile_details(self):
        response = self.client.post(
            "/register/",
            {
                "account_type": "investor",
                "username": "simple-investor",
                "password": "simple-password",
                "full_name": "Ari Simple",
                "email": "simple@example.com",
                "investor_category": "INDIVIDUAL",
            },
        )

        self.assertRedirects(
            response, "/investor-dashboard/", fetch_redirect_response=False
        )
        profile = InvestorProfile.objects.get(user__username="simple-investor")
        self.assertEqual(profile.full_name, "Ari Simple")
        self.assertEqual(profile.contact_number, "")

    def test_organization_registration_requires_name(self):
        response = self.client.post(
            "/register/",
            self.investor_data(investor_category="ORGANIZATION"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Organization name is required")
        self.assertFalse(User.objects.filter(username="new-investor").exists())

    def test_investor_email_must_be_unique_case_insensitively(self):
        User.objects.create_user(username="existing-account", email="ari@example.com")

        response = self.client.post("/register/", self.investor_data())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An account with this email already exists")
        self.assertFalse(User.objects.filter(username="new-investor").exists())


class InvestorApiTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="investor-owner", password="test-password"
        )
        self.investor = InvestorProfile.objects.create(
            user=self.owner,
            category="INDIVIDUAL",
            investor_type="ANGEL",
            full_name="Owner Investor",
        )
        self.other_user = User.objects.create_user(
            username="other-investor", password="test-password"
        )
        InvestorProfile.objects.create(
            user=self.other_user,
            category="INDIVIDUAL",
            investor_type="VC",
            full_name="Other Investor",
        )

    def test_investor_profile_endpoint_is_owner_scoped(self):
        self.client.force_login(self.other_user)

        response = self.client.get("/api/investors/me/profile/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["full_name"], "Other Investor")

    def test_investor_can_edit_profile_information(self):
        self.client.force_login(self.owner)

        response = self.client.patch(
            "/api/investors/me/profile/",
            {
                "full_name": "Updated Investor",
                "city": "Toronto",
                "country": "Canada",
                "short_description": "Focused on practical founders.",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200, response.json())
        self.investor.refresh_from_db()
        self.assertEqual(self.investor.full_name, "Updated Investor")
        self.assertEqual(self.investor.city, "Toronto")
        self.assertEqual(self.investor.country, "Canada")

    def test_non_investor_cannot_access_investor_api(self):
        student = User.objects.create_user(username="student-account")
        self.client.force_login(student)

        response = self.client.get("/api/investors/me/profile/")

        self.assertEqual(response.status_code, 403)

    def test_investor_accounts_cannot_use_existing_discovery_apis(self):
        self.client.force_login(self.owner)
        student_user = User.objects.create_user(username="discovery-student")
        student = Student.objects.create(
            user=student_user,
            college="College",
            course="Engineering",
            year=2,
        )

        for path in (
            "/api/startups/",
            "/api/startups/jobs/",
            "/api/students/",
            f"/api/students/{student.id}/",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(
            self.client.post("/api/startups/", {}).status_code, 403
        )
        self.assertEqual(
            self.client.post("/api/students/", {}).status_code, 403
        )

    def test_investment_capacity_rejects_inverted_range(self):
        self.client.force_login(self.owner)

        response = self.client.patch(
            "/api/investors/me/capacity/",
            {"minimum_amount": "1000.00", "maximum_amount": "500.00"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("maximum_amount", response.json())

    def test_preferences_require_structured_lists(self):
        self.client.force_login(self.owner)

        response = self.client.patch(
            "/api/investors/me/preferences/",
            {"industries": "health"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("industries", response.json())

    def test_verification_api_routes_are_removed(self):
        self.client.force_login(self.owner)

        self.assertEqual(
            self.client.post("/api/investors/me/verification/").status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/investors/me/verification/documents/").status_code,
            404,
        )
        self.assertEqual(
            self.client.get("/api/investors/admin/verifications/").status_code,
            404,
        )
        self.assertEqual(self.investor.verification_status, "UNVERIFIED")

    def test_suspended_investor_cannot_use_investor_api(self):
        self.investor.account_status = "SUSPENDED"
        self.investor.save(update_fields=["account_status"])
        self.client.force_login(self.owner)

        response = self.client.get("/api/investors/me/profile/")

        self.assertEqual(response.status_code, 403)

    def test_public_profile_needs_visibility_but_not_verification(self):
        private_response = self.client.get(
            f"/api/investors/profiles/{self.investor.public_id}/"
        )
        self.assertEqual(private_response.status_code, 404)

        self.investor.visibility = "PUBLIC"
        self.investor.save(update_fields=["visibility"])
        public_response = self.client.get(
            f"/api/investors/profiles/{self.investor.public_id}/"
        )
        self.assertEqual(public_response.status_code, 200)
        self.assertNotIn("verified", public_response.json())
        self.assertNotIn("email", public_response.json())
        self.assertNotIn("contact_number", public_response.json())

    def test_admin_verification_decision_route_is_removed(self):
        staff_user = User.objects.create_superuser(
            username="suspension-admin",
            email="suspension@example.com",
            password="test-password",
        )
        self.client.force_login(staff_user)

        response = self.client.post(
            f"/api/investors/admin/verifications/{self.investor.id}/decision/",
            {"decision": "SUSPENDED", "feedback": "Verification concerns."},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 404)

    def test_investor_dashboard_and_public_profile_page_follow_visibility(self):
        self.client.force_login(self.owner)
        dashboard = self.client.get("/investor-dashboard/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, "Welcome, Owner Investor!")
        self.assertContains(dashboard, 'href="/profile/"')
        self.assertContains(dashboard, "Explore Startups")
        self.assertNotContains(dashboard, 'data-discovery-mode="recommended"')
        self.assertEqual(
            self.client.get(f"/investors/{self.investor.public_id}/").status_code,
            404,
        )

        self.investor.visibility = "PUBLIC"
        self.investor.save(update_fields=["visibility"])
        public_page = self.client.get(f"/investors/{self.investor.public_id}/")
        self.assertEqual(public_page.status_code, 200)
        self.assertNotContains(public_page, "Locations:")
        self.assertNotContains(public_page, "Open to international opportunities")


class InvestmentInterestRequestTests(TestCase):
    def setUp(self):
        self.startup_owner = User.objects.create_user(
            username="interest-startup-owner",
            email="founder@example.com",
            password="test-password",
        )
        self.startup = Startup.objects.create(
            owner=self.startup_owner,
            name="Interest Startup",
            description="A startup raising funds.",
        )
        self.profile = FundraisingProfile.objects.create(
            startup=self.startup,
            profile_slug="interest-startup",
            status="PUBLISHED",
        )
        self.requirement = FundingRequirement.objects.create(
            fundraising_profile=self.profile,
            funding_stage="SEED",
            funding_amount="50000.00",
            currency="USD",
            funding_type="EQUITY",
            fundraising_status="ACTIVE",
            current_valuation="100000.00",
            funding_purpose=["PRODUCT"],
            is_draft=False,
        )
        self.investor_user = User.objects.create_user(
            username="interest-investor",
            email="investor@example.com",
            password="test-password",
        )
        self.investor = InvestorProfile.objects.create(
            user=self.investor_user,
            category="INDIVIDUAL",
            investor_type="ANGEL",
            full_name="Interest Investor",
            organization_name="Northstar Capital",
        )
        self.submit_url = (
            f"/api/investors/startups/{self.profile.profile_slug}/"
            f"funding-requirements/{self.requirement.pk}/interest/"
        )
        self.client.force_login(self.investor_user)

    def submit_interest(self):
        return self.client.post(
            self.submit_url,
            {
                "investment_amount": "20000.00",
                "investment_type": "EQUITY",
                "message": "Interested in discussing the opportunity.",
            },
            content_type="application/json",
        )

    def test_investor_submission_snapshots_currency_and_notifies_both_parties(self):
        response = self.submit_interest()

        self.assertEqual(response.status_code, 201, response.json())
        interest_request = InvestmentInterestRequest.objects.get()
        self.assertEqual(interest_request.currency, "USD")
        self.assertEqual(interest_request.investor, self.investor)
        self.assertEqual(interest_request.status, "PENDING")
        self.assertEqual(
            list(interest_request.status_history.values_list("status", flat=True)),
            ["PENDING"],
        )
        self.assertEqual(Notification.objects.count(), 2)

    def test_duplicate_submission_is_rejected(self):
        self.assertEqual(self.submit_interest().status_code, 201)

        response = self.submit_interest()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(InvestmentInterestRequest.objects.count(), 1)
        self.assertEqual(Notification.objects.count(), 2)

    def test_founder_and_investor_can_complete_more_information_workflow(self):
        submission = self.submit_interest()
        self.assertEqual(submission.status_code, 201, submission.json())
        request_id = submission.json()["id"]
        action_url = f"/api/investors/startup-requests/{request_id}/"

        self.client.force_login(self.startup_owner)
        requested_info = self.client.patch(
            action_url,
            {"action": "REQUEST_INFO"},
            content_type="application/json",
        )
        self.assertEqual(requested_info.status_code, 200, requested_info.json())
        self.assertEqual(requested_info.json()["status"], "MORE_INFO_REQUESTED")

        self.client.force_login(self.investor_user)
        reply = self.client.patch(
            f"/api/investors/me/interest-requests/{request_id}/",
            {"message": "We can invest within the next quarter."},
            content_type="application/json",
        )
        self.assertEqual(reply.status_code, 200, reply.json())
        self.assertEqual(reply.json()["status"], "PENDING")

        self.client.force_login(self.startup_owner)
        accepted = self.client.patch(
            action_url,
            {"action": "ACCEPT"},
            content_type="application/json",
        )
        self.assertEqual(accepted.status_code, 200, accepted.json())
        self.assertEqual(accepted.json()["status"], "ACCEPTED")
        self.assertEqual(
            list(
                InvestmentInterestHistory.objects.filter(
                    interest_request_id=request_id
                ).values_list("status", flat=True)
            ),
            ["PENDING", "MORE_INFO_REQUESTED", "PENDING", "ACCEPTED"],
        )
        self.assertEqual(Notification.objects.count(), 8)

    def test_founder_sees_contact_and_dilution_but_other_startups_do_not(self):
        submission = self.submit_interest()
        self.assertEqual(submission.status_code, 201, submission.json())
        request_id = submission.json()["id"]

        self.client.force_login(self.startup_owner)
        response = self.client.get("/api/investors/startup-requests/")
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()[0]["investor_email"], "investor@example.com")
        self.assertEqual(
            response.json()[0]["estimated_equity_dilution_percentage"],
            16.67,
        )

        other_owner = User.objects.create_user(username="other-interest-startup")
        Startup.objects.create(
            owner=other_owner,
            name="Other Interest Startup",
            description="Another startup.",
        )
        self.client.force_login(other_owner)
        self.assertEqual(self.client.get("/api/investors/startup-requests/").json(), [])
        self.assertEqual(
            self.client.patch(
                f"/api/investors/startup-requests/{request_id}/",
                {"action": "ACCEPT"},
                content_type="application/json",
            ).status_code,
            404,
        )


class InvestorDiscoveryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="discovery-investor", password="test-password"
        )
        self.investor = InvestorProfile.objects.create(
            user=self.user,
            category="INDIVIDUAL",
            investor_type="ANGEL",
            full_name="Discovery Investor",
        )
        self.client.force_login(self.user)

    def create_profile(self, name="Bright AI", **overrides):
        startup = Startup.objects.create(
            owner=User.objects.create_user(
                username=f"owner-{name.lower().replace(' ', '-')}"
            ),
            name=name,
            description="Tools for better farming.",
            industry="CleanTech",
            location="Austin, Texas",
        )
        values = {
            "startup": startup,
            "profile_slug": name.lower().replace(" ", "-"),
            "tagline": "Climate insight for growers",
            "city": "Austin",
            "state": "Texas",
            "country": "United States",
            "stage": "MVP",
            "description": "Tools for better farming.",
            "status": "PUBLISHED",
            "published_at": timezone.now(),
        }
        values.update(overrides)
        return FundraisingProfile.objects.create(**values)

    def add_funding(self, profile, **overrides):
        values = {
            "fundraising_profile": profile,
            "funding_stage": "SEED",
            "funding_amount": "50000.00",
            "currency": "USD",
            "funding_type": "EQUITY",
            "fundraising_status": "ACTIVE",
            "funding_purpose": ["PRODUCT"],
            "funding_description": "Build the next product release.",
            "is_draft": False,
        }
        values.update(overrides)
        return FundingRequirement.objects.create(**values)

    def test_discovery_only_returns_publicly_discoverable_profiles_and_combines_filters(self):
        visible = self.create_profile()
        self.add_funding(visible)
        ProductShowcase.objects.create(
            profile=visible,
            product_name="Farm Solar Insights",
            description="Solar sensors for growers.",
            development_stage="Prototype",
        )
        StartupAchievement.objects.create(profile=visible, paying_customers=4)
        self.create_profile(
            "Hidden Startup",
            profile_slug="hidden-startup",
            section_visibility={
                **FundraisingProfile._meta.get_field("section_visibility").default(),
                "startup_overview": "PRIVATE",
            },
        )
        self.create_profile(
            "Draft Startup",
            profile_slug="draft-startup",
            status="DRAFT",
        )

        response = self.client.get(
            "/api/investors/discover/",
            {
                "search": "solar",
                "industry": "CleanTech",
                "stage": "SEED",
                "product_stage": "PROTOTYPE",
                "funding_min": "40000",
                "funding_max": "60000",
                "currency": "USD",
                "has_paying_customers": "true",
            },
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["count"], 1)
        result = payload["results"][0]
        self.assertEqual(result["profile_slug"], visible.profile_slug)
        self.assertEqual(result["funding"]["amount"], "50000.00")
        self.assertIn("match", result)

    def test_strict_range_rejects_recommendation_outside_currency_safe_range(self):
        profile = self.create_profile()
        self.add_funding(profile, funding_amount="50000.00", currency="USD")
        InvestmentPreferences.objects.create(
            investor=self.investor,
            industries=["CleanTech"],
            stages=["SEED"],
            funding_types=["EQUITY"],
        )
        InvestmentCapacity.objects.create(
            investor=self.investor,
            minimum_amount="10000.00",
            maximum_amount="20000.00",
            currency="USD",
            strict_investment_range=True,
        )

        recommendations = self.client.get("/api/investors/recommendations/")
        self.assertEqual(recommendations.status_code, 200, recommendations.content)
        self.assertEqual(recommendations.json()["count"], 0)

        all_startups = self.client.get("/api/investors/discover/").json()
        self.assertEqual(all_startups["results"][0]["match"]["score"], 0)
        self.assertFalse(all_startups["results"][0]["match"]["compatible"])
        self.assertIn(
            "strict investment range",
            " ".join(all_startups["results"][0]["match"]["caveats"]),
        )

    def test_missing_match_data_is_scored_zero_and_explained(self):
        profile = self.create_profile(stage="")
        profile.city = ""
        profile.state = ""
        profile.country = ""
        profile.startup.industry = ""
        profile.startup.location = ""
        profile.startup.save(update_fields=["industry", "location"])
        profile.save(update_fields=["stage", "city", "state", "country"])
        InvestmentPreferences.objects.create(
            investor=self.investor,
            industries=["Healthcare"],
            stages=["SEED"],
            funding_types=["EQUITY"],
            business_models=["B2B"],
            cities=["Boston"],
        )

        result = self.client.get("/api/investors/discover/").json()["results"][0]
        match = result["match"]

        self.assertEqual(match["score"], 0)
        self.assertEqual(set(match["criteria"].values()), {0.0})
        self.assertTrue(any("Industry is unavailable" in item for item in match["caveats"]))
        self.assertTrue(any("stages are unavailable" in item for item in match["caveats"]))
        self.assertTrue(any("Funding amount is unavailable" in item for item in match["caveats"]))
        self.assertTrue(any("Funding type is unavailable" in item for item in match["caveats"]))

    def test_funding_filters_require_currency_and_results_are_paginated_and_sorted(self):
        lower = self.create_profile("Lower Raise")
        higher = self.create_profile("Higher Raise")
        self.add_funding(lower, funding_amount="15000.00")
        self.add_funding(higher, funding_amount="80000.00")

        invalid = self.client.get(
            "/api/investors/discover/", {"funding_min": "1000"}
        )
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("currency", invalid.json())

        response = self.client.get(
            "/api/investors/discover/",
            {"sort": "funding_high", "page_size": "1"},
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["count"], 2)
        self.assertEqual(len(response.json()["results"]), 1)
        self.assertEqual(
            response.json()["results"][0]["profile_slug"], higher.profile_slug
        )
        self.assertIsNotNone(response.json()["next"])

    def test_shortlist_notes_and_recent_visits_are_investor_scoped(self):
        profile = self.create_profile()
        other_user = User.objects.create_user(username="second-discovery-investor")
        other_investor = InvestorProfile.objects.create(
            user=other_user,
            category="INDIVIDUAL",
            investor_type="ANGEL",
            full_name="Other Investor",
        )

        added = self.client.post(
            "/api/investors/me/shortlist/",
            {"profile_slug": profile.profile_slug},
            content_type="application/json",
        )
        self.assertEqual(added.status_code, 201, added.content)
        item_id = added.json()["id"]
        self.assertEqual(
            self.client.patch(
                f"/api/investors/me/shortlist/{item_id}/",
                {"private_note": "Follow up after the demo."},
                content_type="application/json",
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/investors/me/shortlist/").json()["results"][0][
                "private_note"
            ],
            "Follow up after the demo.",
        )

        visited = self.client.post(
            "/api/investors/me/recently-viewed/",
            {"profile_slug": profile.profile_slug},
            content_type="application/json",
        )
        self.assertEqual(visited.status_code, 201, visited.content)
        self.assertEqual(
            self.client.get("/api/investors/me/recently-viewed/").json()["count"],
            1,
        )

        other_investor.shortlisted_startups.create(
            fundraising_profile=profile
        )
        other_investor_item = other_investor.shortlisted_startups.get()
        denied = self.client.delete(
            f"/api/investors/me/shortlist/{other_investor_item.id}/"
        )
        self.assertEqual(denied.status_code, 404)

    def test_investor_public_profile_only_includes_public_documents(self):
        profile = self.create_profile(
            section_visibility={
                **FundraisingProfile._meta.get_field("section_visibility").default(),
                "documents": "PUBLIC",
            }
        )
        for visibility in ("PUBLIC", "RESTRICTED", "PRIVATE"):
            FundraisingDocument.objects.create(
                profile=profile,
                title=f"{visibility} file",
                document_type="OTHER",
                file=f"fundraising/documents/{visibility.lower()}.pdf",
                visibility=visibility,
            )

        response = self.client.get(
            f"/api/fundraising/public/{profile.profile_slug}/"
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            [document["visibility"] for document in response.json()["documents"]],
            ["PUBLIC"],
        )
