from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from startups.models import Startup
from student.models import Student

from .models import (
    FundingMilestone,
    FundingRequirement,
    FundraisingDocument,
    FundraisingProfile,
    FundraisingTeamMember,
    ProductShowcase,
)
from .serializers import FundingRequirementSerializer


class FundraisingApiTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="fundraising-owner")
        self.other_owner = User.objects.create_user(username="other-owner")
        self.student_user = User.objects.create_user(username="fundraising-student")
        self.startup = Startup.objects.create(
            owner=self.owner,
            name="Fundraise Co",
            description="Building useful products",
            industry="Technology",
        )
        self.other_startup = Startup.objects.create(
            owner=self.other_owner,
            name="Other Co",
            description="Other company",
        )
        Student.objects.create(
            user=self.student_user,
            college="College",
            course="Engineering",
            year=3,
        )
        self.client = APIClient()

    def test_startup_can_create_and_update_profile(self):
        self.client.force_authenticate(self.owner)
        created = self.client.post(
            "/api/fundraising/me/",
            {"tagline": "Build the future", "stage": "MVP", "status": "DRAFT"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        updated = self.client.patch(
            "/api/fundraising/me/",
            {"problem_statement": "A real problem"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["problem_statement"], "A real problem")

    def test_duplicate_profile_is_rejected_and_other_startup_isolated(self):
        profile = FundraisingProfile.objects.create(
            startup=self.startup,
            tagline="One profile",
        )
        self.client.force_authenticate(self.owner)
        duplicate = self.client.post(
            "/api/fundraising/me/",
            {"tagline": "Duplicate"},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)

        self.client.force_authenticate(self.other_owner)
        self.assertEqual(
            self.client.get("/api/fundraising/team/").status_code,
            404,
        )

        from .models import FundraisingTeamMember
        member = FundraisingTeamMember.objects.create(
            profile=profile,
            full_name="Founder",
            designation="CEO",
        )
        self.client.force_authenticate(self.other_owner)
        self.assertEqual(
            self.client.delete(
                f"/api/fundraising/team/{member.id}/"
            ).status_code,
            404,
        )

    def test_student_cannot_manage_fundraising_profile(self):
        self.client.force_authenticate(self.student_user)
        self.assertEqual(
            self.client.get("/api/fundraising/me/").status_code,
            404,
        )

    def test_restricted_document_download_is_owner_only(self):
        profile = FundraisingProfile.objects.create(startup=self.startup)
        document = FundraisingDocument.objects.create(
            profile=profile,
            title="Pitch Deck",
            document_type="PITCH_DECK",
            visibility="RESTRICTED",
            file=SimpleUploadedFile(
                "pitch.pdf",
                b"%PDF-1.4 test",
                content_type="application/pdf",
            ),
        )
        self.client.force_authenticate(self.owner)
        self.assertEqual(
            self.client.get(
                f"/api/fundraising/documents/{document.id}/download/"
            ).status_code,
            200,
        )
        self.client.force_authenticate(self.other_owner)
        self.assertEqual(
            self.client.get(
                f"/api/fundraising/documents/{document.id}/download/"
            ).status_code,
            404,
        )


class FundingRequirementApiTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="funding-owner")
        self.other_owner = User.objects.create_user(username="funding-other-owner")
        self.student_user = User.objects.create_user(username="funding-student")
        self.startup = Startup.objects.create(
            owner=self.owner,
            name="Funding Startup",
            description="A company",
        )
        self.other_startup = Startup.objects.create(
            owner=self.other_owner,
            name="Other Funding Startup",
            description="Another company",
        )
        self.profile = FundraisingProfile.objects.create(startup=self.startup)
        self.other_profile = FundraisingProfile.objects.create(
            startup=self.other_startup
        )
        Student.objects.create(
            user=self.student_user,
            college="College",
            course="Engineering",
            year=2,
        )
        self.client = APIClient()

    def test_create_update_and_delete_requirement(self):
        self.client.force_authenticate(self.owner)
        created = self.client.post(
            "/api/fundraising/requirements/",
            {
                "funding_stage": "SEED",
                "funding_amount": "2500000.00",
                "currency": "INR",
                "funding_type": "EQUITY",
                "fundraising_status": "PLANNING",
                "funding_purpose": ["PRODUCT", "HIRING"],
                "is_draft": True,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        requirement_id = created.data["id"]
        self.assertEqual(created.data["unallocated_amount"], Decimal("2500000.00"))

        updated = self.client.patch(
            f"/api/fundraising/requirements/{requirement_id}/",
            {"funding_amount": "3000000.00"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["funding_amount"], "3000000.00")
        self.assertEqual(
            self.client.delete(
                f"/api/fundraising/requirements/{requirement_id}/"
            ).status_code,
            204,
        )

    def test_allocation_percentages_completion_and_overallocation_validation(self):
        requirement = FundingRequirement.objects.create(
            fundraising_profile=self.profile,
            funding_amount="2500000.00",
        )
        self.client.force_authenticate(self.owner)
        allocation_url = (
            f"/api/fundraising/requirements/{requirement.id}/allocations/"
        )
        first = self.client.post(
            allocation_url,
            {"category": "PRODUCT", "amount": "1000000.00"},
            format="json",
        )
        second = self.client.post(
            allocation_url,
            {"category": "MARKETING", "amount": "1500000.00"},
            format="json",
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data["percentage"], "40.00")
        self.assertEqual(second.status_code, 201)

        complete = self.client.patch(
            f"/api/fundraising/requirements/{requirement.id}/",
            {"allocation_complete": True},
            format="json",
        )
        self.assertEqual(complete.status_code, 200)
        self.assertEqual(complete.data["allocated_total"], Decimal("2500000"))
        over = self.client.post(
            allocation_url,
            {"category": "HIRING", "amount": "1.00"},
            format="json",
        )
        self.assertEqual(over.status_code, 400)

    def test_completed_allocations_must_equal_request(self):
        requirement = FundingRequirement.objects.create(
            fundraising_profile=self.profile,
            funding_amount="1000.00",
        )
        self.client.force_authenticate(self.owner)
        response = self.client.patch(
            f"/api/fundraising/requirements/{requirement.id}/",
            {"allocation_complete": True},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_published_requirement_requires_overview_fields(self):
        self.client.force_authenticate(self.owner)
        response = self.client.post(
            "/api/fundraising/requirements/",
            {"funding_amount": "1000.00", "is_draft": False},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("funding_stage", response.data)

    def test_allocation_edit_delete_and_milestone_delete(self):
        requirement = FundingRequirement.objects.create(
            fundraising_profile=self.profile,
            funding_amount="1000.00",
        )
        self.client.force_authenticate(self.owner)
        allocations_url = (
            f"/api/fundraising/requirements/{requirement.id}/allocations/"
        )
        allocation = self.client.post(
            allocations_url,
            {"category": "PRODUCT", "amount": "500.00"},
            format="json",
        )
        self.assertEqual(allocation.status_code, 201)
        edited = self.client.patch(
            f"{allocations_url}{allocation.data['id']}/",
            {"amount": "750.00"},
            format="json",
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.data["percentage"], "75.00")
        self.assertEqual(
            self.client.delete(
                f"{allocations_url}{allocation.data['id']}/"
            ).status_code,
            204,
        )

        milestones_url = (
            f"/api/fundraising/requirements/{requirement.id}/milestones/"
        )
        milestone = self.client.post(
            milestones_url,
            {"title": "Launch", "expected_outcome": "Public release"},
            format="json",
        )
        self.assertEqual(milestone.status_code, 201)
        self.assertEqual(
            self.client.delete(
                f"{milestones_url}{milestone.data['id']}/"
            ).status_code,
            204,
        )

    def test_milestone_crud_and_owner_isolation(self):
        requirement = FundingRequirement.objects.create(
            fundraising_profile=self.profile,
            funding_amount="1000.00",
        )
        self.client.force_authenticate(self.owner)
        milestones_url = (
            f"/api/fundraising/requirements/{requirement.id}/milestones/"
        )
        created = self.client.post(
            milestones_url,
            {
                "title": "Launch MVP",
                "expected_completion_date": "2027-01-31",
                "estimated_budget": "500.00",
                "expected_outcome": "First customers",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        milestone_id = created.data["id"]
        updated = self.client.patch(
            f"{milestones_url}{milestone_id}/",
            {"title": "Launch public MVP"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)

        self.client.force_authenticate(self.other_owner)
        self.assertEqual(
            self.client.get(
                f"/api/fundraising/requirements/{requirement.id}/"
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(
                f"{milestones_url}{milestone_id}/"
            ).status_code,
            404,
        )

        self.client.force_authenticate(self.student_user)
        self.assertEqual(
            self.client.get("/api/fundraising/requirements/").status_code,
            404,
        )


class FundraisingPublishingTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="publishing-owner")
        self.other_owner = User.objects.create_user(username="publishing-other")
        self.admin = User.objects.create_superuser(
            username="publishing-admin",
            email="admin@example.com",
            password="test-password",
        )
        self.startup = Startup.objects.create(
            owner=self.owner,
            name="Publishable Startup",
            description="A complete startup overview",
            industry="Technology",
        )
        self.profile = FundraisingProfile.objects.create(
            startup=self.startup,
            stage="MVP",
            description="A detailed startup description",
            problem_statement="The problem",
            proposed_solution="The solution",
        )
        self.other_startup = Startup.objects.create(
            owner=self.other_owner,
            name="Other Startup",
            description="Another startup",
            industry="Healthcare",
        )
        self.other_profile = FundraisingProfile.objects.create(
            startup=self.other_startup
        )
        self.client = APIClient()

    def complete_profile(self):
        ProductShowcase.objects.create(
            profile=self.profile,
            product_name="Launchpad",
            description="A product",
        )
        FundraisingTeamMember.objects.create(
            profile=self.profile,
            full_name="Founder",
            designation="CEO",
        )
        FundingRequirement.objects.create(
            fundraising_profile=self.profile,
            funding_stage="SEED",
            funding_amount="2500000.00",
            funding_type="EQUITY",
            funding_purpose=["PRODUCT"],
            funding_description="Build and launch our product.",
            is_draft=False,
        )

    def test_equity_dilution_estimate_uses_funding_amount_and_current_valuation(self):
        requirement = FundingRequirement.objects.create(
            fundraising_profile=self.profile,
            funding_amount=Decimal("2500000.00"),
            current_valuation=Decimal("10000000.00"),
            funding_type="EQUITY",
        )

        data = FundingRequirementSerializer(requirement).data
        self.assertEqual(
            data["estimated_equity_dilution_percentage"],
            Decimal("20.00"),
        )

        requirement.current_valuation = None
        requirement.save()
        self.assertIsNone(
            FundingRequirementSerializer(requirement).data[
                "estimated_equity_dilution_percentage"
            ]
        )

        requirement.current_valuation = Decimal("10000000.00")
        requirement.funding_type = "DEBT"
        requirement.save()
        self.assertIsNone(
            FundingRequirementSerializer(requirement).data[
                "estimated_equity_dilution_percentage"
            ]
        )

    def test_startup_publishes_and_unpublishes_without_admin_review(self):
        self.client.force_authenticate(self.owner)
        self.profile.stage = ""
        self.profile.save(update_fields=["stage"])
        incomplete = self.client.post("/api/fundraising/me/publish/")
        self.assertEqual(incomplete.status_code, 400)
        self.assertTrue(incomplete.data["readiness"]["missing"])

        self.profile.stage = "MVP"
        self.profile.save(update_fields=["stage"])
        self.complete_profile()
        readiness = self.client.get("/api/fundraising/me/readiness/")
        self.assertEqual(readiness.status_code, 200)
        self.assertTrue(readiness.data["ready"])
        self.assertEqual(readiness.data["percentage"], 100)

        published = self.client.post("/api/fundraising/me/publish/")
        self.assertEqual(published.status_code, 200)
        self.assertEqual(published.data["status"], "PUBLISHED")
        self.assertTrue(published.data["profile_slug"])
        public_url = f"/api/fundraising/public/{published.data['profile_slug']}/"
        public_response = self.client.get(public_url)
        self.assertEqual(public_response.status_code, 200)
        self.assertIn("products", public_response.data)

        edited = self.client.patch(
            "/api/fundraising/me/",
            {"tagline": "Edit while published"},
            format="json",
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.data["status"], "PUBLISHED")
        self.assertEqual(self.client.get(public_url).status_code, 200)

        unpublished = self.client.post("/api/fundraising/me/unpublish/")
        self.assertEqual(unpublished.status_code, 200)
        self.assertEqual(self.client.get(public_url).status_code, 404)

        self.client.post("/api/fundraising/me/draft/")
        self.assertEqual(
            self.client.get("/api/fundraising/me/readiness/").data["status"],
            "DRAFT",
        )
        self.assertEqual(self.client.get(public_url).status_code, 404)

    def test_admin_review_routes_are_removed(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post("/api/fundraising/me/submit/").status_code, 404)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get("/api/fundraising/admin/reviews/").status_code, 404)

    def test_public_visibility_and_restricted_documents_are_enforced(self):
        self.complete_profile()
        team_member = self.profile.team_members.get()
        team_member.public_consent = True
        team_member.save(update_fields=["public_consent"])
        restricted_document = FundraisingDocument.objects.create(
            profile=self.profile,
            title="Confidential deck",
            document_type="PITCH_DECK",
            visibility="RESTRICTED",
            file=SimpleUploadedFile(
                "deck.pdf",
                b"%PDF-1.4 content",
                content_type="application/pdf",
            ),
        )
        public_document = FundraisingDocument.objects.create(
            profile=self.profile,
            title="Public certificate",
            document_type="CERTIFICATE",
            visibility="PUBLIC",
            file=SimpleUploadedFile(
                "certificate.pdf",
                b"%PDF-1.4 public",
                content_type="application/pdf",
            ),
        )
        private_document = FundraisingDocument.objects.create(
            profile=self.profile,
            title="Internal forecast",
            document_type="FINANCIAL_PROJECTIONS",
            visibility="PRIVATE",
            file=SimpleUploadedFile(
                "forecast.xlsx",
                b"internal data",
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
        )
        self.profile.section_visibility = dict(
            self.profile.section_visibility,
            documents="PUBLIC",
        )
        self.profile.save(update_fields=["section_visibility"])
        self.client.force_authenticate(self.owner)
        published = self.client.post("/api/fundraising/me/publish/")
        self.client.force_authenticate(user=None)
        public = self.client.get(
            f"/api/fundraising/public/{published.data['profile_slug']}/"
        )
        self.assertEqual(
            [item["title"] for item in public.data["documents"]],
            ["Public certificate"],
        )
        self.assertNotIn("file", public.data["documents"][0])
        self.assertNotIn("Confidential deck", str(public.data))
        self.assertNotIn("Internal forecast", str(public.data))
        self.assertEqual(len(public.data["team_members"]), 1)
        restricted_url = f"/api/fundraising/documents/{restricted_document.id}/download/"
        public_url = f"/api/fundraising/documents/{public_document.id}/download/"
        private_url = f"/api/fundraising/documents/{private_document.id}/download/"
        self.assertEqual(self.client.get(restricted_url).status_code, 404)
        self.assertEqual(self.client.get(private_url).status_code, 404)
        self.assertEqual(self.client.get(public_url).status_code, 200)

        self.client.force_authenticate(self.other_owner)
        self.assertEqual(
            self.client.get(
                f"/api/fundraising/public/{published.data['profile_slug']}/"
            ).status_code,
            200,
        )
        self.assertEqual(self.client.get(restricted_url).status_code, 200)
        self.assertEqual(self.client.get(private_url).status_code, 404)

        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(restricted_url).status_code, 200)
        self.assertEqual(self.client.get(private_url).status_code, 200)

    def test_visibility_settings_reject_unknown_sections_and_values(self):
        self.client.force_authenticate(self.owner)
        bad_section = self.client.patch(
            "/api/fundraising/me/visibility/",
            {"section_visibility": {"secret": "PUBLIC"}},
            format="json",
        )
        self.assertEqual(bad_section.status_code, 400)
        bad_level = self.client.patch(
            "/api/fundraising/me/visibility/",
            {"section_visibility": {"traction": "EVERYONE"}},
            format="json",
        )
        self.assertEqual(bad_level.status_code, 400)
