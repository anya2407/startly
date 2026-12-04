from rest_framework import serializers

from startups.models import JobApplication

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "category", "title", "message", "url", "read_at", "created_at"]
        read_only_fields = fields


class ProfileEngagementTrackSerializer(serializers.Serializer):
    profile_type = serializers.ChoiceField(choices=("student", "startup"))
    profile_id = serializers.IntegerField(min_value=1)
    event_type = serializers.ChoiceField(
        choices=("GITHUB_CLICK", "LINKEDIN_CLICK", "RESUME_OPEN", "WEBSITE_CLICK")
    )


class ApplicationStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=JobApplication.STATUS_CHOICES)
    note = serializers.CharField(required=False, allow_blank=True, max_length=300)
