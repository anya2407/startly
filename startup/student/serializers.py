from rest_framework import serializers
from pathlib import Path

from .models import Student, StudentProject, Skill, StudentSkill


class StudentProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentProject
        fields = ["id", "title", "url"]
        read_only_fields = ["id"]


class StudentSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    username = serializers.SerializerMethodField()
    first_name = serializers.CharField(
        required=False, allow_blank=True, max_length=150, write_only=True
    )
    last_name = serializers.CharField(
        required=False, allow_blank=True, max_length=150, write_only=True
    )
    email = serializers.EmailField(required=False, allow_blank=True)
    skills = serializers.SerializerMethodField()
    projects = StudentProjectSerializer(many=True, read_only=True)

    def create(self, validated_data):
        email = validated_data.pop("email", None)
        first_name = validated_data.pop("first_name", None)
        last_name = validated_data.pop("last_name", None)
        user = validated_data.pop("user", None)
        if user is None:
            user = self.context["request"].user
        user_fields = []
        if first_name is not None:
            user.first_name = first_name
            user_fields.append("first_name")
        if last_name is not None:
            user.last_name = last_name
            user_fields.append("last_name")
        if email is not None:
            user.email = email
            user_fields.append("email")
        if user_fields:
            user.save(update_fields=user_fields)
        return Student.objects.create(user=user, **validated_data)

    def validate_profile_picture(self, picture):
        extension = Path(picture.name).suffix.lower()
        if picture.size > 5 * 1024 * 1024:
            raise serializers.ValidationError(
                "Profile pictures cannot exceed 5 MB."
            )
        picture.seek(0)
        header = picture.read(12)
        picture.seek(0)

        valid_signatures = {
            ".jpg": header.startswith(b"\xff\xd8\xff"),
            ".jpeg": header.startswith(b"\xff\xd8\xff"),
            ".png": header.startswith(b"\x89PNG\r\n\x1a\n"),
            ".gif": header.startswith((b"GIF87a", b"GIF89a")),
            ".webp": (
                header.startswith(b"RIFF")
                and header[8:12] == b"WEBP"
            ),
        }
        if not valid_signatures.get(extension, False):
            raise serializers.ValidationError(
                "Upload a valid JPEG, PNG, GIF, or WebP image."
            )
        return picture

    def update(self, instance, validated_data):
        email = validated_data.pop("email", None)
        first_name = validated_data.pop("first_name", None)
        last_name = validated_data.pop("last_name", None)

        instance = super().update(instance, validated_data)
        user_fields = []
        if first_name is not None:
            instance.user.first_name = first_name
            user_fields.append("first_name")
        if last_name is not None:
            instance.user.last_name = last_name
            user_fields.append("last_name")
        if email is not None:
            instance.user.email = email
            user_fields.append("email")
        if user_fields:
            instance.user.save(update_fields=user_fields)
        return instance

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["email"] = instance.user.email
        data["first_name"] = instance.user.first_name
        data["last_name"] = instance.user.last_name
        return data

    class Meta:
        model = Student
        fields = [
            "id",
            "user",
            "name",
            "username",
            "first_name",
            "last_name",
            "email",
            "college",
            "course",
            "year",
            "city",
            "country",
            "bio",
            "profile_picture",
            "linkedin_url",
            "github_url",
            "resume",
            "skills",
            "projects",
            "is_open_to_work",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["user"]

    def get_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    def get_username(self, obj):
        return obj.user.username

    def get_skills(self, obj):
        return SkillSerializer(
            (student_skill.skill for student_skill in obj.student_skills.all()),
            many=True
        ).data


class SkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = "__all__"


class StudentSkillSerializer(serializers.ModelSerializer):
    skill = SkillSerializer(read_only=True)

    class Meta:
        model = StudentSkill
        fields = ["id", "student", "skill"]