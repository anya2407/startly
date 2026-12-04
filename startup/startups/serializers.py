from rest_framework import serializers
from pathlib import Path
from .models import (
    Startup,
    StartupSkill,
    JobOpening,
    JobSkill,
    JobApplication,
)
from student.models import Skill, Student


class StartupSerializer(serializers.ModelSerializer):
    def validate_profile_picture(self, picture):
        extension = Path(picture.name).suffix.lower()
        picture.seek(0)
        header = picture.read(12)
        picture.seek(0)
        valid_signature = (
            header.startswith(b"\xff\xd8\xff")
            if extension in {".jpg", ".jpeg"}
            else header.startswith(b"\x89PNG\r\n\x1a\n")
            if extension == ".png"
            else header.startswith(b"RIFF") and header[8:12] == b"WEBP"
            if extension == ".webp"
            else False
        )
        if not valid_signature:
            raise serializers.ValidationError(
                "Upload a valid JPEG, PNG, or WebP profile picture."
            )
        return picture

    class Meta:
        model = Startup
        fields = "__all__"
        read_only_fields = ["owner"]


class StartupSkillSerializer(serializers.ModelSerializer):
    skill = serializers.SerializerMethodField()

    class Meta:
        model = StartupSkill
        fields = ["id", "startup", "skill"]

    def get_skill(self, obj):
        return {
            "id": obj.skill.id,
            "name": obj.skill.name
        }


class JobOpeningSerializer(serializers.ModelSerializer):
    required_skills = serializers.SerializerMethodField()
    company = serializers.SerializerMethodField()
    required_skill_ids = serializers.PrimaryKeyRelatedField(
        queryset=Skill.objects.all(),
        many=True,
        required=False,
        write_only=True,
    )

    class Meta:
        model = JobOpening
        fields = "__all__"
        read_only_fields = ["startup"]

    def get_required_skills(self, obj):
        return [
            job_skill.skill.name
            for job_skill in obj.job_skills.all()
        ]

    def get_company(self, obj):
        company = obj.startup
        return {
            "id": company.id,
            "name": company.name,
            "industry": company.industry,
            "location": company.location,
            "description": company.description,
            "website": company.website,
            "profile_picture": (
                company.profile_picture.url
                if company.profile_picture
                else ""
            ),
        }

    def create(self, validated_data):
        skills = validated_data.pop("required_skill_ids", [])
        job = super().create(validated_data)
        JobSkill.objects.bulk_create(
            [JobSkill(job=job, skill=skill) for skill in skills],
            ignore_conflicts=True,
        )
        return job

    def update(self, instance, validated_data):
        skills = validated_data.pop("required_skill_ids", None)
        job = super().update(instance, validated_data)
        if skills is not None:
            job.job_skills.all().delete()
            JobSkill.objects.bulk_create(
                [JobSkill(job=job, skill=skill) for skill in skills],
                ignore_conflicts=True,
            )
        return job


class JobSkillSerializer(serializers.ModelSerializer):
    skill = serializers.SerializerMethodField()

    class Meta:
        model = JobSkill
        fields = ["id", "job", "skill"]

    def get_skill(self, obj):
        return {
            "id": obj.skill.id,
            "name": obj.skill.name
        }

class JobApplicationSerializer(serializers.ModelSerializer):

    applicant_name = serializers.CharField(max_length=200)
    applicant_email = serializers.EmailField()
    cover_message = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000
    )
    student_name = serializers.SerializerMethodField()
    student_college = serializers.SerializerMethodField()
    student_course = serializers.SerializerMethodField()

    job_title = serializers.SerializerMethodField()
    startup_name = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    status_history = serializers.SerializerMethodField()

    def validate_links(self, value):
        links = [link.strip() for link in value.splitlines() if link.strip()]
        url_field = serializers.URLField()
        errors = []
        for link in links:
            try:
                url_field.run_validation(link)
            except serializers.ValidationError:
                errors.append(f"Invalid URL: {link}")
        if errors:
            raise serializers.ValidationError(errors)
        return "\n".join(links)

    class Meta:
        model = JobApplication

        fields = [
            "id",
            "student",
            "student_name",
            "student_college",
            "student_course",
            "applicant_name",
            "applicant_email",
            "links",
            "resume",
            "job",
            "job_title",
            "startup_name",
            "cover_message",
            "status",
            "status_label",
            "status_history",
            "applied_at",
            "updated_at",
        ]

        read_only_fields = [
            "student",
            "job",
            "status",
            "applied_at",
            "updated_at",
        ]

    def get_student_name(self, obj):
        return obj.applicant_name or str(obj.student)

    def get_student_college(self, obj):
        return obj.student.college

    def get_student_course(self, obj):
        return obj.student.course

    def get_job_title(self, obj):
        return obj.job.title

    def get_startup_name(self, obj):
        return obj.job.startup.name

    def get_status_history(self, obj):
        return [
            {
                "status": entry.status,
                "label": entry.get_status_display(),
                "note": entry.note,
                "changed_at": entry.changed_at,
            }
            for entry in obj.status_history.all()
        ]
