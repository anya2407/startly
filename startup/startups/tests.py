from io import BytesIO
from io import StringIO
import json
import tempfile
from unittest.mock import patch
from zipfile import ZipFile

from django.core import mail
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from .models import JobApplication, JobOpening, JobSkill, Startup
from student.models import Skill, Student, StudentProject, StudentSkill
from fundraising.models import FundraisingProfile
from activity.models import (
    ApplicationStatusHistory,
    Notification,
    ProfileEngagement,
)
from investors.models import InvestorProfile


class StartupApiPermissionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="startup-owner",
            password="test-password"
        )
        self.other_user = User.objects.create_user(
            username="other-user",
            password="test-password"
        )
        self.startup = Startup.objects.create(
            owner=self.owner,
            name="Example Startup",
            description="A test startup"
        )
        self.client = APIClient()

    def test_startup_api_requires_authentication(self):
        response = self.client.get("/api/startups/")

        self.assertEqual(response.status_code, 403)

    def test_startup_accounts_cannot_browse_other_startups_or_jobs(self):
        job = JobOpening.objects.create(
            startup=self.startup,
            title="Engineer",
            description="Build things",
            employment_type="Internship"
        )
        self.client.force_authenticate(user=self.owner)

        urls = [
            "/api/startups/",
            f"/api/startups/{self.startup.id}/",
            "/api/startups/jobs/",
            "/api/startups/industries/",
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 403)

        own_job = self.client.get(f"/api/startups/jobs/{job.id}/")
        self.assertEqual(own_job.status_code, 200)

    def test_startup_can_create_and_list_its_own_jobs(self):
        skill = Skill.objects.create(name="Python")
        self.client.force_authenticate(user=self.owner)

        created = self.client.post(
            f"/api/startups/{self.startup.id}/jobs/",
            {
                "title": "Product Intern",
                "description": "Work with our product team.",
                "location": "Remote",
                "employment_type": "Internship",
                "duration": "3 months",
                "requirements": "Experience with Python and APIs.",
                "is_open": True,
                "required_skill_ids": [skill.id],
            },
            format="json"
        )
        listed = self.client.get(
            f"/api/startups/{self.startup.id}/jobs/"
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([job["id"] for job in listed.data], [created.data["id"]])
        self.assertEqual(created.data["required_skills"], ["Python"])
        self.assertEqual(created.data["duration"], "3 months")
        self.assertEqual(
            created.data["requirements"],
            "Experience with Python and APIs.",
        )
        self.assertEqual(created.data["company"]["name"], self.startup.name)
        self.assertTrue(
            JobSkill.objects.filter(job_id=created.data["id"], skill=skill).exists()
        )
        student_user = User.objects.create_user(username="skills-student")
        Student.objects.create(
            user=student_user,
            college="College",
            course="Engineering",
            year=3,
        )
        self.client.force_authenticate(user=student_user)
        job_detail = self.client.get(f"/api/startups/jobs/{created.data['id']}/")
        job_skills = self.client.get(
            f"/api/startups/jobs/{created.data['id']}/skills/"
        )
        self.assertEqual(job_detail.status_code, 200)
        self.assertEqual(job_detail.data["required_skills"], ["Python"])
        self.assertEqual(job_skills.status_code, 200)
        self.assertEqual(job_skills.data[0]["skill"]["name"], "Python")

    def test_startup_cannot_view_another_startups_job_or_skills(self):
        other_owner = User.objects.create_user(username="job-owner-two")
        other_startup = Startup.objects.create(
            owner=other_owner,
            name="Other Startup",
            description="Hiring",
        )
        job = JobOpening.objects.create(
            startup=other_startup,
            title="Engineer",
            description="Build things",
            employment_type="Internship",
        )
        self.client.force_authenticate(user=self.owner)

        detail = self.client.get(f"/api/startups/jobs/{job.id}/")
        skills = self.client.get(f"/api/startups/jobs/{job.id}/skills/")

        self.assertEqual(detail.status_code, 403)
        self.assertEqual(skills.status_code, 403)

    def test_owner_can_close_and_reopen_jobs(self):
        job = JobOpening.objects.create(
            startup=self.startup,
            title="Engineer",
            description="Build things",
            employment_type="Internship",
        )
        self.client.force_authenticate(user=self.owner)

        closed = self.client.patch(
            f"/api/startups/jobs/{job.id}/",
            {"is_open": False},
            format="json",
        )
        self.assertEqual(closed.status_code, 200)
        self.assertFalse(closed.data["is_open"])

        self.client.force_authenticate(user=self.other_user)
        open_jobs = self.client.get("/api/startups/jobs/?open=true")
        self.assertNotIn(job.id, [item["id"] for item in open_jobs.data])

        self.client.force_authenticate(user=self.owner)
        reopened = self.client.patch(
            f"/api/startups/jobs/{job.id}/",
            {"is_open": True},
            format="json",
        )
        self.assertEqual(reopened.status_code, 200)
        self.assertTrue(reopened.data["is_open"])

    def test_startup_application_list_can_be_filtered_by_job(self):
        job = JobOpening.objects.create(
            startup=self.startup,
            title="Engineer",
            description="Build things",
            employment_type="Internship",
        )
        other_job = JobOpening.objects.create(
            startup=self.startup,
            title="Designer",
            description="Design things",
            employment_type="Full-time",
        )
        student_user = User.objects.create_user(username="job-applicant")
        student = Student.objects.create(
            user=student_user,
            college="College",
            course="Engineering",
            year=3,
        )
        application = JobApplication.objects.create(
            student=student,
            job=job,
            applicant_name="Applicant",
            applicant_email="applicant@example.com",
        )
        JobApplication.objects.create(
            student=student,
            job=other_job,
            applicant_name="Applicant",
            applicant_email="applicant@example.com",
        )
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            f"/api/startups/{self.startup.id}/applications/?job_id={job.id}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [application.id])

    def test_startup_cannot_list_another_startups_jobs(self):
        other_startup_user = User.objects.create_user(
            username="second-startup-owner"
        )
        other_startup = Startup.objects.create(
            owner=other_startup_user,
            name="Other Startup",
            description="Another company"
        )
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            f"/api/startups/{other_startup.id}/jobs/"
        )

        self.assertEqual(response.status_code, 403)

    def test_only_owner_can_create_startup_jobs(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.post(
            f"/api/startups/{self.startup.id}/jobs/",
            {
                "title": "Engineer",
                "description": "Build things",
                "employment_type": "Internship",
                "is_open": True,
            },
            format="json"
        )

        self.assertEqual(response.status_code, 403)

    def test_startup_creation_uses_authenticated_user_as_owner(self):
        creator = User.objects.create_user(
            username="new-startup-owner",
            password="test-password"
        )
        self.client.force_authenticate(user=creator)

        response = self.client.post(
            "/api/startups/",
            {
                "name": "Second Startup",
                "description": "Another startup",
                "owner": self.other_user.id,
            },
            format="json"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["owner"], creator.id)

    def test_my_startup_returns_not_found_without_profile(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.get("/api/startups/me/")

        self.assertEqual(response.status_code, 404)

    def test_startup_owner_can_edit_own_profile_and_fundraising_stage(self):
        FundraisingProfile.objects.create(startup=self.startup)
        self.client.force_authenticate(user=self.owner)

        updated = self.client.patch(
            "/api/startups/me/",
            {
                "name": "Updated Startup",
                "location": "Seattle, USA",
                "description": "A refreshed company description.",
            },
            format="json"
        )
        stage = self.client.patch(
            "/api/fundraising/me/",
            {"stage": "GROWTH"},
            format="json"
        )

        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(stage.status_code, 200, stage.data)
        self.startup.refresh_from_db()
        self.assertEqual(self.startup.name, "Updated Startup")
        self.assertEqual(self.startup.location, "Seattle, USA")
        self.assertEqual(stage.data["stage"], "GROWTH")

    def test_job_skill_filter_matches_any_selected_skill(self):
        python = Skill.objects.create(name="Python")
        rust = Skill.objects.create(name="Rust")
        python_job = JobOpening.objects.create(
            startup=self.startup,
            title="Python Engineer",
            description="",
            employment_type="Internship"
        )
        rust_job = JobOpening.objects.create(
            startup=self.startup,
            title="Rust Engineer",
            description="",
            employment_type="Internship"
        )
        JobSkill.objects.create(job=python_job, skill=python)
        JobSkill.objects.create(job=rust_job, skill=rust)
        student_user = User.objects.create_user(username="job-filter-student")
        Student.objects.create(
            user=student_user,
            college="College",
            course="Engineering",
            year=2
        )
        self.client.force_authenticate(user=student_user)

        response = self.client.get(
            "/api/startups/jobs/?skill=Python&skill=Rust"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {job["id"] for job in response.data},
            {python_job.id, rust_job.id}
        )

    def test_industry_filter_matches_any_selected_industry(self):
        second_owner = User.objects.create_user(
            username="second-startup-owner",
            password="test-password"
        )
        second_startup = Startup.objects.create(
            owner=second_owner,
            name="Second Startup",
            description="Another test startup",
            industry="Healthcare"
        )
        self.startup.industry = "Technology"
        self.startup.save()
        student_user = User.objects.create_user(username="industry-filter-student")
        Student.objects.create(
            user=student_user,
            college="College",
            course="Engineering",
            year=2
        )
        self.client.force_authenticate(user=student_user)

        response = self.client.get(
            "/api/startups/?industry=Technology&industry=Healthcare"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {startup["id"] for startup in response.data},
            {self.startup.id, second_startup.id}
        )


class ApplicationStatusCsrfTests(TestCase):
    def test_status_update_requires_csrf_token_with_session_auth(self):
        owner = User.objects.create_user(
            username="csrf-owner",
            password="test-password"
        )
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(owner)

        response = client.put(
            "/api/startups/applications/1/status/",
            {"status": "ACCEPTED"},
            format="json"
        )

        self.assertEqual(response.status_code, 403)


class JobApplicationSubmissionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="application-startup",
            password="test-password"
        )
        self.startup = Startup.objects.create(
            owner=self.owner,
            name="Application Startup",
            description="Hiring"
        )
        self.job = JobOpening.objects.create(
            startup=self.startup,
            title="Engineer",
            description="Build things",
            employment_type="Internship"
        )
        self.student_user = User.objects.create_user(
            username="applicant",
            password="test-password",
            first_name="Ari",
            last_name="Student",
            email="profile@example.com"
        )
        self.student = Student.objects.create(
            user=self.student_user,
            college="College",
            course="Engineering",
            year=3,
            linkedin_url="https://linkedin.com/in/applicant",
            github_url="https://github.com/applicant"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.student_user)

    def test_submission_saves_edited_details_and_uploaded_resume(self):
        resume = SimpleUploadedFile(
            "application-resume.pdf",
            b"%PDF-1.4 application resume",
            content_type="application/pdf"
        )

        response = self.client.post(
            f"/api/startups/jobs/{self.job.id}/apply/",
            {
                "applicant_name": "Ari Updated",
                "applicant_email": "ari@example.com",
                "links": "https://portfolio.example.com\nhttps://github.com/ari",
                "cover_message": "I would love to join.",
                "resume": resume,
            },
            format="multipart"
        )

        self.assertEqual(response.status_code, 201)
        application = JobApplication.objects.get(pk=response.data["id"])
        self.assertEqual(application.applicant_name, "Ari Updated")
        self.assertEqual(application.applicant_email, "ari@example.com")
        self.assertEqual(
            application.links,
            "https://portfolio.example.com\nhttps://github.com/ari"
        )
        self.assertEqual(application.cover_message, "I would love to join.")
        self.assertTrue(application.resume)
        application.resume.delete(save=False)

    def test_submission_copies_profile_resume_by_default(self):
        self.student.resume.save(
            "profile-resume.pdf",
            SimpleUploadedFile(
                "profile-resume.pdf",
                b"%PDF-1.4 profile resume",
                content_type="application/pdf"
            )
        )
        profile_resume_name = self.student.resume.name

        response = self.client.post(
            f"/api/startups/jobs/{self.job.id}/apply/",
            {
                "applicant_name": "Ari Student",
                "applicant_email": "profile@example.com",
                "links": "https://linkedin.com/in/applicant",
                "use_profile_resume": "true",
            },
            format="multipart"
        )

        self.assertEqual(response.status_code, 201)
        application = JobApplication.objects.get(pk=response.data["id"])
        self.assertTrue(application.resume)
        self.assertNotEqual(application.resume.name, profile_resume_name)
        with application.resume.open("rb") as submitted_resume:
            self.assertEqual(
                submitted_resume.read(),
                b"%PDF-1.4 profile resume"
            )
        application.resume.delete(save=False)
        self.student.resume.delete(save=False)

    def test_submission_rejects_invalid_link(self):
        response = self.client.post(
            f"/api/startups/jobs/{self.job.id}/apply/",
            {
                "applicant_name": "Ari Student",
                "applicant_email": "profile@example.com",
                "links": "javascript:alert(1)",
            },
            format="multipart"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("links", response.data)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="notifications@startly.test",
    )
    def test_submission_creates_status_history_and_email_notifications(self):
        self.owner.email = "startup@example.com"
        self.owner.save(update_fields=["email"])

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"/api/startups/jobs/{self.job.id}/apply/",
                {
                    "applicant_name": "Ari Student",
                    "applicant_email": "profile@example.com",
                },
                format="multipart",
            )

        self.assertEqual(response.status_code, 201, response.data)
        application = JobApplication.objects.get(student=self.student, job=self.job)
        self.assertEqual(
            list(application.status_history.values_list("status", flat=True)),
            ["PENDING"],
        )
        self.assertEqual(
            Notification.objects.filter(category="APPLICATION").count(),
            2,
        )
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(Notification.objects.filter(email_status="SENT").count(), 2)

    def test_application_lifecycle_records_each_transition_and_notifies_student(self):
        submitted = self.client.post(
            f"/api/startups/jobs/{self.job.id}/apply/",
            {
                "applicant_name": "Ari Student",
                "applicant_email": "profile@example.com",
            },
            format="multipart",
        )
        self.assertEqual(submitted.status_code, 201, submitted.data)
        application_id = submitted.data["id"]

        self.client.force_authenticate(user=self.owner)
        viewed = self.client.get("/api/startups/my-applications/")
        self.assertEqual(viewed.status_code, 200)
        self.assertEqual(viewed.data[0]["status"], "VIEWED")
        for new_status in ("UNDER_REVIEW", "SHORTLISTED", "ACCEPTED"):
            response = self.client.put(
                f"/api/startups/applications/{application_id}/status/",
                {"status": new_status},
                format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data["status"], new_status)

        application = JobApplication.objects.get(pk=application_id)
        self.assertEqual(
            list(application.status_history.values_list("status", flat=True)),
            ["PENDING", "VIEWED", "UNDER_REVIEW", "SHORTLISTED", "ACCEPTED"],
        )
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.student_user,
                title="Your application was accepted",
            ).exists()
        )
        rejected = self.client.put(
            f"/api/startups/applications/{application_id}/status/",
            {"status": "REJECTED"},
            format="json",
        )
        self.assertEqual(rejected.status_code, 400)

    def test_student_can_withdraw_an_active_application(self):
        submitted = self.client.post(
            f"/api/startups/jobs/{self.job.id}/apply/",
            {
                "applicant_name": "Ari Student",
                "applicant_email": "profile@example.com",
            },
            format="multipart",
        )
        response = self.client.post(
            f"/api/activity/applications/{submitted.data['id']}/withdraw/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "WITHDRAWN")
        self.assertEqual(
            list(
                ApplicationStatusHistory.objects.filter(
                    application_id=submitted.data["id"]
                ).values_list("status", flat=True)
            ),
            ["PENDING", "WITHDRAWN"],
        )

    def test_startup_can_see_saved_application_details(self):
        application = JobApplication.objects.create(
            student=self.student,
            job=self.job,
            applicant_name="Ari Applicant",
            applicant_email="ari@example.com",
            links="https://portfolio.example.com",
            cover_message="Short note"
        )
        self.client.force_authenticate(user=self.owner)

        response = self.client.get(
            f"/api/startups/{self.startup.id}/applications/"
        )

        self.assertEqual(response.status_code, 200)
        result = response.data[0]
        self.assertEqual(result["id"], application.id)
        self.assertEqual(result["student_name"], "Ari Applicant")
        self.assertEqual(result["applicant_email"], "ari@example.com")
        self.assertEqual(result["links"], "https://portfolio.example.com")


class StudentJobMatchTests(TestCase):
    def setUp(self):
        self.startup_user = User.objects.create_user(username="match-startup")
        self.startup = Startup.objects.create(
            owner=self.startup_user,
            name="Match Labs",
            description="A hiring startup",
        )
        self.student_user = User.objects.create_user(
            username="match-student",
            first_name="Mira",
        )
        self.student = Student.objects.create(
            user=self.student_user,
            college="City University",
            course="Computer Science",
            year=3,
            bio="I build Python tools.",
        )
        self.python = Skill.objects.create(name="Python")
        self.django = Skill.objects.create(name="Django")
        self.docker = Skill.objects.create(name="Docker")
        StudentSkill.objects.create(student=self.student, skill=self.python)
        self.job = JobOpening.objects.create(
            startup=self.startup,
            title="Backend Engineer",
            description="Build Python and Django APIs. Deploy with Docker.",
            employment_type="Full-time",
        )
        for skill in (self.python, self.django, self.docker):
            JobSkill.objects.create(job=self.job, skill=skill)
        self.client = APIClient()

    def test_startup_match_uses_owned_job_and_student_data(self):
        self.client.force_authenticate(user=self.startup_user)
        response = self.client.get(
            f"/api/startups/jobs/{self.job.id}/students/{self.student.id}/match/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["job_id"], self.job.id)
        self.assertEqual(response.data["student_id"], self.student.id)
        self.assertGreaterEqual(response.data["score"], 0)
        self.assertLessEqual(response.data["score"], 10)
        self.assertIn("Python", response.data["matched_skills"])
        self.assertEqual(response.data["sources"]["resume"], "not_uploaded")
        self.assertEqual(response.data["sources"]["github"], "not_provided")
        self.assertLessEqual(len(response.data["matched_skills"]), 5)
        self.assertLessEqual(len(response.data["missing_skills"]), 5)

    def test_match_rejects_non_startup_and_other_startup_job_access(self):
        other_user = User.objects.create_user(username="other-match-startup")
        other_startup = Startup.objects.create(
            owner=other_user,
            name="Other Match Labs",
            description="Another hiring startup",
        )
        other_job = JobOpening.objects.create(
            startup=other_startup,
            title="Other role",
            description="Build software",
            employment_type="Full-time",
        )
        self.client.force_authenticate(user=self.startup_user)
        foreign_job = self.client.get(
            f"/api/startups/jobs/{other_job.id}/students/{self.student.id}/match/"
        )
        self.assertEqual(foreign_job.status_code, 404)

        self.client.force_authenticate(user=self.student_user)
        non_startup = self.client.get(
            f"/api/startups/jobs/{self.job.id}/students/{self.student.id}/match/"
        )
        self.assertEqual(non_startup.status_code, 403)

    @patch("startups.matching.urlopen")
    def test_public_github_repositories_contribute_match_keywords(self, mocked_urlopen):
        self.student.bio = ""
        self.student.github_url = "https://github.com/mira-code"
        self.student.student_skills.all().delete()
        self.student.save()
        response_context = mocked_urlopen.return_value.__enter__.return_value
        response_context.status = 200
        response_context.read.return_value = json.dumps([
            {
                "name": "student-portfolio",
                "description": "Python Django project",
                "language": "Python",
                "topics": ["django"],
                "fork": False,
            }
        ]).encode()
        self.client.force_authenticate(user=self.startup_user)

        response = self.client.get(
            f"/api/startups/jobs/{self.job.id}/students/{self.student.id}/match/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["sources"]["github"], "available")
        self.assertIn("Python", response.data["matched_skills"])
        self.assertIn("Django", response.data["matched_skills"])
        mocked_urlopen.assert_called_once()

    @patch("startups.matching.urlopen", side_effect=TimeoutError)
    def test_inaccessible_github_does_not_prevent_profile_matching(self, mocked_urlopen):
        self.student.github_url = "https://github.com/mira-code"
        self.student.save()
        self.client.force_authenticate(user=self.startup_user)

        response = self.client.get(
            f"/api/startups/jobs/{self.job.id}/students/{self.student.id}/match/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["sources"]["github"], "inaccessible")
        self.assertIn("Python", response.data["matched_skills"])
        mocked_urlopen.assert_called_once()

    def test_pdf_and_docx_resume_text_is_extracted(self):
        pdf_stream = b"BT /F1 12 Tf 10 100 Td (Python Django APIs) Tj ET"
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Length " + str(len(pdf_stream)).encode() + b" >>\nstream\n"
            + pdf_stream + b"\nendstream",
        ]
        pdf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for index, content in enumerate(objects, start=1):
            offsets.append(len(pdf))
            pdf.extend(f"{index} 0 obj\n".encode() + content + b"\nendobj\n")
        xref_offset = len(pdf)
        pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
        pdf.extend(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            pdf.extend(f"{offset:010d} 00000 n \n".encode())
        pdf.extend(
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n".encode()
        )

        docx = BytesIO()
        with ZipFile(docx, "w") as archive:
            archive.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/'
                'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>'
                'Python Django APIs</w:t></w:r></w:p></w:body></w:document>',
            )

        from startups.matching import extract_resume_text

        with tempfile.TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                for filename, content in (
                    ("resume.pdf", bytes(pdf)),
                    ("resume.docx", docx.getvalue()),
                ):
                    self.student.resume.save(
                        filename,
                        ContentFile(content),
                        save=True,
                    )
                    source_status, text = extract_resume_text(self.student)
                    self.assertEqual(source_status, "available")
                    self.assertIn("Python", text)
                    self.student.resume.delete(save=True)


class SeedDataCommandTests(TestCase):
    def test_review_demo_seed_is_idempotent_and_preserves_review_status(self):
        owner = User.objects.create_user(username="riya.sharma")
        startup = Startup.objects.create(
            owner=owner,
            name="Aarohan Health Systems",
            description="A healthcare technology startup.",
        )
        job = JobOpening.objects.create(
            startup=startup,
            title="Python Backend Intern",
            description="Build backend services for healthcare products.",
            employment_type="Internship",
        )

        call_command("seed_job_review_demo", stdout=StringIO())
        applications = list(job.applications.order_by("applicant_name"))

        self.assertEqual(len(applications), 2)
        self.assertEqual(
            {application.status for application in applications},
            {"PENDING"},
        )
        self.assertTrue(
            all(
                application.status_history.filter(status="PENDING").exists()
                for application in applications
            )
        )

        applications[0].status = "UNDER_REVIEW"
        applications[0].save(update_fields=["status"])
        call_command("seed_job_review_demo", stdout=StringIO())

        self.assertEqual(job.applications.count(), 2)
        applications[0].refresh_from_db()
        self.assertEqual(applications[0].status, "UNDER_REVIEW")

    def test_seed_command_creates_rich_student_profiles_idempotently(self):
        call_command("seed_data", stdout=StringIO())
        first_counts = (
            InvestorProfile.objects.count(),
            FundraisingProfile.objects.filter(status="PUBLISHED").count(),
            ApplicationStatusHistory.objects.count(),
            ProfileEngagement.objects.count(),
            Notification.objects.count(),
        )
        call_command("seed_data", stdout=StringIO())

        self.assertEqual(Student.objects.count(), 8)
        self.assertEqual(StudentProject.objects.count(), 16)
        self.assertEqual(JobApplication.objects.count(), 10)
        self.assertEqual(first_counts[0], 3)
        self.assertEqual(first_counts[1], 5)
        self.assertGreater(first_counts[2], 10)
        self.assertGreater(first_counts[3], 30)
        self.assertGreater(first_counts[4], 10)
        self.assertEqual(
            first_counts,
            (
                InvestorProfile.objects.count(),
                FundraisingProfile.objects.filter(status="PUBLISHED").count(),
                ApplicationStatusHistory.objects.count(),
                ProfileEngagement.objects.count(),
                Notification.objects.count(),
            ),
        )

        student = Student.objects.get(user__username="rahul")
        self.assertEqual(student.user.email, "rahul.sharma@example.com")
        self.assertTrue(student.linkedin_url)
        self.assertTrue(student.github_url)
        self.assertGreaterEqual(student.student_skills.count(), 5)
        self.assertGreaterEqual(student.projects.count(), 2)

        application = JobApplication.objects.get(
            student=student,
            job__title="Backend Developer Intern"
        )
        self.assertEqual(application.applicant_name, "Rahul Sharma")
        self.assertEqual(
            application.applicant_email,
            "rahul.sharma@example.com"
        )
        self.assertIn("Django", application.cover_message)
