from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from activity.models import ApplicationStatusHistory
from startups.models import JobApplication, JobOpening, Startup
from student.models import Skill, Student, StudentSkill


APPLICANTS = (
    {
        "username": "demo_ananya_iyer",
        "first_name": "Ananya",
        "last_name": "Iyer",
        "email": "ananya.iyer@example.com",
        "college": "Pune Institute of Computer Technology",
        "course": "B.Tech Computer Engineering",
        "year": 3,
        "city": "Pune",
        "bio": (
            "Computer engineering student who has built Django REST APIs "
            "and worked with PostgreSQL."
        ),
        "skills": ("Python", "Django", "REST APIs", "PostgreSQL", "Git"),
        "cover_message": (
            "I have built and tested Django REST APIs backed by PostgreSQL "
            "and would love to contribute to your engineering team."
        ),
    },
    {
        "username": "demo_dev_malhotra",
        "first_name": "Dev",
        "last_name": "Malhotra",
        "email": "dev.malhotra@example.com",
        "college": "Vellore Institute of Technology",
        "course": "B.Tech Information Technology",
        "year": 3,
        "city": "Vellore",
        "bio": (
            "Information technology student interested in backend systems, "
            "databases, and reliable software delivery."
        ),
        "skills": ("Python", "SQL", "Docker", "JavaScript", "Git"),
        "cover_message": (
            "My coursework and projects have given me hands-on experience "
            "with Python, SQL, and Docker. I am keen to grow as a backend intern."
        ),
    },
)


class Command(BaseCommand):
    help = "Add two reviewable sample applicants to the Aarohan demo job."

    @transaction.atomic
    def handle(self, *args, **kwargs):
        startup = Startup.objects.filter(
            owner__username="riya.sharma",
            name="Aarohan Health Systems",
        ).first()
        if startup is None:
            raise CommandError(
                "Aarohan Health Systems owned by riya.sharma was not found."
            )

        job = JobOpening.objects.filter(
            startup=startup,
            title="Python Backend Intern",
        ).first()
        if job is None:
            raise CommandError(
                "The Python Backend Intern job was not found for Aarohan "
                "Health Systems."
            )

        created_count = 0
        for index, applicant in enumerate(APPLICANTS):
            user, user_created = User.objects.get_or_create(
                username=applicant["username"],
                defaults={
                    "first_name": applicant["first_name"],
                    "last_name": applicant["last_name"],
                    "email": applicant["email"],
                },
            )
            if user_created:
                user.set_unusable_password()
                user.save(update_fields=["password"])

            student, _ = Student.objects.get_or_create(
                user=user,
                defaults={
                    "college": applicant["college"],
                    "course": applicant["course"],
                    "year": applicant["year"],
                    "city": applicant["city"],
                    "country": "India",
                    "bio": applicant["bio"],
                },
            )

            for skill_name in applicant["skills"]:
                skill, _ = Skill.objects.get_or_create(name=skill_name)
                StudentSkill.objects.get_or_create(student=student, skill=skill)

            application, created = JobApplication.objects.get_or_create(
                student=student,
                job=job,
                defaults={
                    "applicant_name": (
                        f'{applicant["first_name"]} {applicant["last_name"]}'
                    ),
                    "applicant_email": applicant["email"],
                    "cover_message": applicant["cover_message"],
                    "status": "PENDING",
                },
            )
            if not created:
                continue

            application.applied_at = timezone.now() - timedelta(days=index + 1)
            application.save(update_fields=["applied_at"])
            ApplicationStatusHistory.objects.create(
                application=application,
                status="PENDING",
                changed_by=user,
                note="Application submitted.",
            )
            created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Created {created_count} new applicants; "
                f"{len(APPLICANTS)} demo applicants are available for review."
            )
        )
