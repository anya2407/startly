from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from student.models import Student, Skill
from investors.models import InvestorProfile
from django.db.models import Q
from django.db import transaction
from pathlib import Path
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from .models import (
    Startup,
    StartupSkill,
    JobOpening,
    JobSkill,
    JobApplication,
)

from .serializers import (
    StartupSerializer,
    StartupSkillSerializer,
    JobOpeningSerializer,
    JobSkillSerializer,
    JobApplicationSerializer,
)
from activity.serializers import ApplicationStatusUpdateSerializer
from activity.services import (
    mark_application_viewed,
    record_application_status,
    record_profile_view,
    transition_application,
)
from .matching import calculate_student_job_match


def is_startup_account(user):
    return Startup.objects.filter(owner=user).exists()


def is_investor_account(user):
    return InvestorProfile.objects.filter(user=user).exists()


class StartupListCreateView(APIView):

    def get(self, request):
        if is_investor_account(request.user):
            return Response(
                {"detail": "Investor accounts cannot browse startups."},
                status=status.HTTP_403_FORBIDDEN
            )
        if is_startup_account(request.user):
            return Response(
                {"detail": "Startup accounts cannot browse other startups."},
                status=status.HTTP_403_FORBIDDEN
            )

        startups = Startup.objects.all()

        skills = request.query_params.getlist("skill")
        keyword = request.query_params.get("keyword")
        industries = request.query_params.getlist("industry")
        hiring = request.query_params.get("hiring")

        if skills:
            skill_filter = Q()
            for skill in skills:
                skill_filter |= Q(
                    startup_skills__skill__name__iexact=skill
                )
            startups = startups.filter(skill_filter)

        if keyword:
            startups = startups.filter(
                name__icontains=keyword
            ) | startups.filter(
                description__icontains=keyword
            )

        if industries:
            industry_filter = Q()
            for industry in industries:
                industry_filter |= Q(industry__iexact=industry)
            startups = startups.filter(industry_filter)

        if hiring:
            startups = startups.filter(
                is_hiring=hiring.lower() == "true"
            )

        startups = startups.distinct()

        serializer = StartupSerializer(
            startups,
            many=True
        )

        return Response(serializer.data)

    def post(self, request):
        if is_investor_account(request.user):
            return Response(
                {"detail": "Investor accounts cannot create startup profiles."},
                status=status.HTTP_403_FORBIDDEN
            )
        if Startup.objects.filter(owner=request.user).exists():
            return Response(
                {"error": "A startup profile already exists for this account"},
                status=status.HTTP_400_BAD_REQUEST
            )

        serializer = StartupSerializer(
            data=request.data
        )

        if serializer.is_valid():
            serializer.save(owner=request.user)

            return Response(
                serializer.data,
                status=status.HTTP_201_CREATED
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )


class StartupDetailView(APIView):

    def get_object(self, pk):
        try:
            return Startup.objects.get(pk=pk)
        except Startup.DoesNotExist:
            return None

    def get(self, request, pk):
        if is_investor_account(request.user):
            return Response(
                {"detail": "Investor accounts cannot browse startup profiles."},
                status=status.HTTP_403_FORBIDDEN
            )
        if is_startup_account(request.user):
            return Response(
                {"detail": "Startup accounts cannot browse startup profiles."},
                status=status.HTTP_403_FORBIDDEN
            )

        startup = self.get_object(pk)

        if startup is None:
            return Response(
                {"error": "Startup not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        record_profile_view(startup, request.user)
        serializer = StartupSerializer(startup)

        return Response(serializer.data)

    def put(self, request, pk):
        startup = self.get_object(pk)

        if startup is None:
            return Response(
                {"error": "Startup not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if startup.owner_id != request.user.id:
            return Response(
                {"error": "You are not allowed to update this startup"},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = StartupSerializer(
            startup,
            data=request.data
        )

        if serializer.is_valid():
            serializer.save()

            return Response(serializer.data)

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )

    def delete(self, request, pk):
        startup = self.get_object(pk)

        if startup is None:
            return Response(
                {"error": "Startup not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if startup.owner_id != request.user.id:
            return Response(
                {"error": "You are not allowed to delete this startup"},
                status=status.HTTP_403_FORBIDDEN
            )

        startup.delete()

        return Response(
            {"message": "Startup deleted successfully"},
            status=status.HTTP_204_NO_CONTENT
        )

class StartupSkillView(APIView):

    def get(self, request, startup_id):
        if is_investor_account(request.user):
            return Response(
                {"detail": "Investor accounts cannot browse startup profiles."},
                status=status.HTTP_403_FORBIDDEN
            )
        if is_startup_account(request.user):
            return Response(
                {"detail": "Startup accounts cannot browse startup profiles."},
                status=status.HTTP_403_FORBIDDEN
            )

        startup_skills = StartupSkill.objects.filter(
            startup_id=startup_id
        )

        serializer = StartupSkillSerializer(
            startup_skills,
            many=True
        )

        return Response(serializer.data)

    def post(self, request, startup_id):
        skill_id = request.data.get("skill_id")

        if not skill_id:
            return Response(
                {"error": "skill_id is required"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            startup = Startup.objects.get(id=startup_id)
        except Startup.DoesNotExist:
            return Response(
                {"error": "Startup not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if startup.owner_id != request.user.id:
            return Response(
                {"error": "You are not allowed to update this startup's skills"},
                status=status.HTTP_403_FORBIDDEN
            )

        try:
            skill = Skill.objects.get(id=skill_id)
        except Skill.DoesNotExist:
            return Response(
                {"error": "Skill not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if StartupSkill.objects.filter(
            startup=startup,
            skill=skill
        ).exists():
            return Response(
                {"error": "Startup already has this skill"},
                status=status.HTTP_400_BAD_REQUEST
            )

        startup_skill = StartupSkill.objects.create(
            startup=startup,
            skill=skill
        )

        serializer = StartupSkillSerializer(startup_skill)

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED
        )


class StartupSkillDeleteView(APIView):

    def delete(self, request, startup_id, skill_id):

        try:
            startup_skill = StartupSkill.objects.get(
                startup_id=startup_id,
                skill_id=skill_id
            )
        except StartupSkill.DoesNotExist:
            return Response(
                {"error": "Startup skill not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if startup_skill.startup.owner_id != request.user.id:
            return Response(
                {"error": "You are not allowed to update this startup's skills"},
                status=status.HTTP_403_FORBIDDEN
            )

        startup_skill.delete()

        return Response(
            {"message": "Skill removed from startup"},
            status=status.HTTP_204_NO_CONTENT
        )

class JobOpeningListCreateView(APIView):

    def get(self, request, startup_id):
        if is_investor_account(request.user):
            return Response(
                {"detail": "Investor accounts cannot browse job listings."},
                status=status.HTTP_403_FORBIDDEN
            )
        if is_startup_account(request.user):
            if not Startup.objects.filter(
                id=startup_id,
                owner=request.user
            ).exists():
                return Response(
                    {"detail": "You can only manage your own job listings."},
                    status=status.HTTP_403_FORBIDDEN
                )

        jobs = JobOpening.objects.filter(
            startup_id=startup_id
        ).select_related(
            "startup"
        ).prefetch_related("job_skills__skill")

        serializer = JobOpeningSerializer(jobs, many=True)
        return Response(serializer.data)

    def post(self, request, startup_id):

        try:
            startup = Startup.objects.get(id=startup_id)
        except Startup.DoesNotExist:
            return Response(
                {"error": "Startup not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if startup.owner_id != request.user.id:
            return Response(
                {"error": "You are not allowed to create jobs for this startup"},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = JobOpeningSerializer(data=request.data)

        if serializer.is_valid():
            serializer.save(startup=startup)
            return Response(
                serializer.data,
                status=status.HTTP_201_CREATED
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )


class JobOpeningDetailView(APIView):

    def get_object(self, pk):
        try:
            return JobOpening.objects.select_related(
                "startup"
            ).prefetch_related(
                "job_skills__skill"
            ).get(pk=pk)
        except JobOpening.DoesNotExist:
            return None

    def get(self, request, pk):
        if is_investor_account(request.user):
            return Response(
                {"detail": "Investor accounts cannot browse job listings."},
                status=status.HTTP_403_FORBIDDEN
            )
        job = self.get_object(pk)

        if job is None:
            return Response(
                {"error": "Job opening not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if (
            is_startup_account(request.user)
            and job.startup.owner_id != request.user.id
        ):
            return Response(
                {"detail": "You can only view your own job listings."},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = JobOpeningSerializer(job)
        return Response(serializer.data)

    def update(self, request, pk, partial):

        job = self.get_object(pk)

        if job is None:
            return Response(
                {"error": "Job opening not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if job.startup.owner_id != request.user.id:
            return Response(
                {"error": "You are not allowed to update this job"},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = JobOpeningSerializer(
            job,
            data=request.data,
            partial=partial,
        )

        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )

    def put(self, request, pk):
        return self.update(request, pk, partial=False)

    def patch(self, request, pk):
        return self.update(request, pk, partial=True)

    def delete(self, request, pk):

        job = self.get_object(pk)

        if job is None:
            return Response(
                {"error": "Job opening not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if job.startup.owner_id != request.user.id:
            return Response(
                {"error": "You are not allowed to delete this job"},
                status=status.HTTP_403_FORBIDDEN
            )

        job.delete()

        return Response(
            {"message": "Job opening deleted successfully"},
            status=status.HTTP_204_NO_CONTENT
        )

class JobSkillView(APIView):

    def get(self, request, job_id):
        if is_investor_account(request.user):
            return Response(
                {"detail": "Investor accounts cannot browse job listings."},
                status=status.HTTP_403_FORBIDDEN
            )
        try:
            job = JobOpening.objects.select_related("startup").get(pk=job_id)
        except JobOpening.DoesNotExist:
            return Response(
                {"error": "Job opening not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if (
            is_startup_account(request.user)
            and job.startup.owner_id != request.user.id
        ):
            return Response(
                {"detail": "You can only view skills for your own job listings."},
                status=status.HTTP_403_FORBIDDEN
            )

        job_skills = JobSkill.objects.filter(
            job=job
        ).select_related("skill")

        serializer = JobSkillSerializer(job_skills, many=True)

        return Response(serializer.data)

    def post(self, request, job_id):

        skill_id = request.data.get("skill_id")

        if not skill_id:
            return Response(
                {"error": "skill_id is required"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            job = JobOpening.objects.get(id=job_id)
        except JobOpening.DoesNotExist:
            return Response(
                {"error": "Job opening not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if job.startup.owner_id != request.user.id:
            return Response(
                {"error": "You are not allowed to update this job's skills"},
                status=status.HTTP_403_FORBIDDEN
            )

        try:
            skill = Skill.objects.get(id=skill_id)
        except Skill.DoesNotExist:
            return Response(
                {"error": "Skill not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if JobSkill.objects.filter(job=job, skill=skill).exists():
            return Response(
                {"error": "Job already has this skill"},
                status=status.HTTP_400_BAD_REQUEST
            )

        job_skill = JobSkill.objects.create(
            job=job,
            skill=skill
        )

        serializer = JobSkillSerializer(job_skill)

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED
        )


class JobSkillDeleteView(APIView):

    def delete(self, request, job_id, skill_id):

        try:
            job_skill = JobSkill.objects.get(
                job_id=job_id,
                skill_id=skill_id
            )
        except JobSkill.DoesNotExist:
            return Response(
                {"error": "Job does not have this skill"},
                status=status.HTTP_404_NOT_FOUND
            )

        if job_skill.job.startup.owner_id != request.user.id:
            return Response(
                {"error": "You are not allowed to update this job's skills"},
                status=status.HTTP_403_FORBIDDEN
            )

        job_skill.delete()

        return Response(
            {"message": "Skill removed from job"},
            status=status.HTTP_204_NO_CONTENT
        )

class JobListView(APIView):

    def get(self, request):
        if is_investor_account(request.user):
            return Response(
                {"detail": "Investor accounts cannot browse job listings."},
                status=status.HTTP_403_FORBIDDEN
            )
        if is_startup_account(request.user):
            return Response(
                {"detail": "Startup accounts cannot browse job listings."},
                status=status.HTTP_403_FORBIDDEN
            )

        jobs = JobOpening.objects.select_related(
            "startup"
        ).prefetch_related("job_skills__skill").all()

        skills = request.query_params.getlist("skill")
        keyword = request.query_params.get("keyword")
        location = request.query_params.get("location")
        employment_type = request.query_params.get("employment_type")
        is_open = request.query_params.get("open")

        if skills:
            skill_filter = Q()
            for skill in skills:
                skill_filter |= Q(job_skills__skill__name__iexact=skill)
            jobs = jobs.filter(skill_filter)

        if keyword:
            jobs = jobs.filter(
                title__icontains=keyword
            ) | jobs.filter(
                description__icontains=keyword
            )

        if location:
            jobs = jobs.filter(
                location__icontains=location
            )

        if employment_type:
            jobs = jobs.filter(
                employment_type__iexact=employment_type
            )

        if is_open:
            jobs = jobs.filter(
                is_open=is_open.lower() == "true"
            )

        jobs = jobs.distinct()

        serializer = JobOpeningSerializer(jobs, many=True)

        return Response(serializer.data)

class JobApplicationCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, job_id):

        try:
            student = Student.objects.get(
                user=request.user
            )
        except Student.DoesNotExist:
            return Response(
                {
                    "error":
                    "No student profile found for this account."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        try:
            job = JobOpening.objects.get(
                id=job_id
            )
        except JobOpening.DoesNotExist:
            return Response(
                {
                    "error":
                    "Job not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if not job.is_open:
            return Response(
                {
                    "error":
                    "This job is no longer open."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        if JobApplication.objects.filter(
            student=student,
            job=job
        ).exists():

            return Response(
                {
                    "error":
                    "You have already applied to this job."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        serializer = JobApplicationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        application = serializer.save(student=student, job=job)
        use_profile_resume = request.data.get("use_profile_resume")
        if (
            not application.resume
            and use_profile_resume in (True, "true", "1", "on")
            and student.resume
        ):
            student.resume.open("rb")
            try:
                application.resume.save(
                    Path(student.resume.name).name,
                    student.resume.file,
                    save=False
                )
                application.save(update_fields=["resume"])
            finally:
                student.resume.close()

        record_application_status(
            application,
            "PENDING",
            request.user,
            note="Application submitted.",
        )
        serializer = JobApplicationSerializer(
            application
        )

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED
        )

class StartupApplicationListView(APIView):

    def get(self, request, startup_id):

        try:
            startup = Startup.objects.get(id=startup_id)
        except Startup.DoesNotExist:
            return Response(
                {"error": "Startup not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        if startup.owner_id != request.user.id:
            return Response(
                {"error": "You are not allowed to view these applications"},
                status=status.HTTP_403_FORBIDDEN
            )

        applications = JobApplication.objects.filter(
            job__startup=startup
        ).select_related(
            "student",
            "student__user",
            "job"
        ).prefetch_related("status_history")

        job_id = request.query_params.get("job_id")
        if job_id:
            try:
                job_id = int(job_id)
            except (TypeError, ValueError):
                return Response(
                    {"detail": "job_id must be a valid job ID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not JobOpening.objects.filter(
                id=job_id,
                startup=startup,
            ).exists():
                return Response(
                    {"detail": "Job opening not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            applications = applications.filter(job_id=job_id)

        for application in applications.filter(status="PENDING"):
            mark_application_viewed(application, request.user)

        serializer = JobApplicationSerializer(
            applications,
            many=True
        )

        return Response(serializer.data)

class JobApplicationStatusView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def put(self, request, application_id):

        try:
            application = JobApplication.objects.select_related(
                "job",
                "job__startup"
            ).select_for_update().get(id=application_id)

        except JobApplication.DoesNotExist:
            return Response(
                {"error": "Application not found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Make sure this application belongs to
        # the startup owned by the logged-in user
        if application.job.startup.owner != request.user:
            return Response(
                {"error": "You are not allowed to modify this application"},
                status=status.HTTP_403_FORBIDDEN
            )

        status_serializer = ApplicationStatusUpdateSerializer(data=request.data)
        status_serializer.is_valid(raise_exception=True)
        new_status = status_serializer.validated_data["status"]
        transition_application(
            application,
            new_status,
            request.user,
            note=status_serializer.validated_data.get("note", ""),
        )

        serializer = JobApplicationSerializer(application)

        return Response(serializer.data)

class IndustryListView(APIView):

    def get(self, request):
        if is_investor_account(request.user):
            return Response(
                {"detail": "Investor accounts cannot browse startup profiles."},
                status=status.HTTP_403_FORBIDDEN
            )
        if is_startup_account(request.user):
            return Response(
                {"detail": "Startup accounts cannot browse other startups."},
                status=status.HTTP_403_FORBIDDEN
            )

        industries = (
            Startup.objects
            .exclude(industry="")
            .exclude(industry__isnull=True)
            .values_list("industry", flat=True)
            .distinct()
            .order_by("industry")
        )

        return Response(list(industries))

class MyStartupView(APIView):
    permission_classes = [IsAuthenticated]

    def get_startup(self, request):
        try:
            return Startup.objects.get(owner=request.user)
        except Startup.DoesNotExist:
            return None

    def get(self, request):
        startup = self.get_startup(request)
        if startup is None:
            return Response(
                {"detail": "No startup profile found for this account."},
                status=status.HTTP_404_NOT_FOUND
            )
        serializer = StartupSerializer(startup)
        return Response(serializer.data)

    def patch(self, request):
        startup = self.get_startup(request)
        if startup is None:
            return Response(
                {"detail": "No startup profile found for this account."},
                status=status.HTTP_404_NOT_FOUND
            )
        serializer = StartupSerializer(
            startup,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

class MyStartupApplicationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            startup = Startup.objects.get(owner=request.user)
        except Startup.DoesNotExist:
            return Response(
                {"detail": "No startup profile found for this account."},
                status=status.HTTP_404_NOT_FOUND
            )

        applications = JobApplication.objects.filter(
            job__startup=startup
        ).select_related(
            "student",
            "student__user",
            "job",
        ).prefetch_related(
            "status_history",
        ).order_by("-applied_at")

        for application in applications.filter(status="PENDING"):
            mark_application_viewed(application, request.user)

        serializer = JobApplicationSerializer(
            applications,
            many=True
        )

        return Response(serializer.data)


class StudentJobMatchView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, job_id, student_id):
        if not is_startup_account(request.user):
            return Response(
                {"detail": "Only startup accounts can match students to jobs."},
                status=status.HTTP_403_FORBIDDEN,
            )
        job = get_object_or_404(
            JobOpening.objects.select_related("startup").prefetch_related(
                "job_skills__skill"
            ),
            pk=job_id,
            startup__owner=request.user,
        )
        student = get_object_or_404(
            Student.objects.select_related("user").prefetch_related(
                "student_skills__skill",
                "projects",
            ),
            pk=student_id,
        )
        return Response(calculate_student_job_match(job, student))