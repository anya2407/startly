from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from investors.models import (
    InvestorProfile,
    InvestorShortlistItem,
    InvestorStartupVisit,
)
from startups.models import JobApplication, Startup
from startups.serializers import JobApplicationSerializer
from student.models import Student

from .models import Notification, ProfileBookmark, ProfileEngagement
from .serializers import (
    NotificationSerializer,
    ProfileEngagementTrackSerializer,
)
from .services import (
    STUDENT_WITHDRAWABLE_STATUSES,
    transition_application,
)


def has_platform_role(user):
    return (
        Student.objects.filter(user=user).exists()
        or Startup.objects.filter(owner=user).exists()
        or InvestorProfile.objects.filter(user=user).exists()
    )


def page_series(queryset, date_field, days=7):
    today = timezone.localdate()
    first_day = today - timedelta(days=days - 1)
    grouped = (
        queryset.filter(**{f"{date_field}__date__gte": first_day})
        .annotate(day=TruncDate(date_field))
        .values("day")
        .annotate(value=Count("id"))
        .order_by("day")
    )
    counts = {row["day"]: row["value"] for row in grouped}
    return [
        {
            "date": (first_day + timedelta(days=index)).isoformat(),
            "label": (
                f"{(first_day + timedelta(days=index)).strftime('%b')} "
                f"{(first_day + timedelta(days=index)).day}"
            ),
            "value": counts.get(first_day + timedelta(days=index), 0),
        }
        for index in range(days)
    ]


class ActivityPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 50


class NotificationsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not has_platform_role(request.user):
            return Response(
                {"detail": "A Startly profile is required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        unread = request.query_params.get("unread")
        if unread not in (None, "true", "false"):
            return Response(
                {"unread": "Use true or false."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        queryset = Notification.objects.filter(recipient=request.user)
        if unread == "true":
            queryset = queryset.filter(read_at__isnull=True)
        elif unread == "false":
            queryset = queryset.filter(read_at__isnull=False)

        paginator = ActivityPagination()
        page = paginator.paginate_queryset(queryset, request)
        response = paginator.get_paginated_response(
            NotificationSerializer(page, many=True).data
        )
        response.data["unread_count"] = Notification.objects.filter(
            recipient=request.user,
            read_at__isnull=True,
        ).count()
        return response


class NotificationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, notification_id):
        notification = get_object_or_404(
            Notification,
            pk=notification_id,
            recipient=request.user,
        )
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at"])
        return Response(NotificationSerializer(notification).data)


class MarkAllNotificationsReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not has_platform_role(request.user):
            return Response(
                {"detail": "A Startly profile is required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        updated = Notification.objects.filter(
            recipient=request.user,
            read_at__isnull=True,
        ).update(read_at=timezone.now())
        return Response({"marked_read": updated})


class ProfileEngagementTrackView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ProfileEngagementTrackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        event_type = data["event_type"]

        if data["profile_type"] == "student":
            profile = get_object_or_404(Student, pk=data["profile_id"])
            if InvestorProfile.objects.filter(user=request.user).exists():
                return Response(
                    {"detail": "Investor accounts cannot browse student profiles."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            supported_events = {
                "GITHUB_CLICK": profile.github_url,
                "LINKEDIN_CLICK": profile.linkedin_url,
                "RESUME_OPEN": profile.resume,
            }
            if event_type not in supported_events:
                return Response(
                    {"event_type": "This event does not apply to a student profile."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not supported_events[event_type]:
                return Response(
                    {"event_type": "The student profile has no matching link or document."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            target_field = "student_profile"
            is_owner = profile.user_id == request.user.id
            visitor_is_startup = Startup.objects.filter(owner=request.user).exists()
            if not is_owner and not visitor_is_startup:
                return Response(
                    {"detail": "Only the profile owner or a startup can track this interaction."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        else:
            profile = get_object_or_404(Startup, pk=data["profile_id"])
            if not profile.website:
                return Response(
                    {"event_type": "The startup profile has no website."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if event_type != "WEBSITE_CLICK":
                return Response(
                    {"event_type": "Only website clicks apply to a startup profile."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            is_owner = profile.owner_id == request.user.id
            visitor_is_student = Student.objects.filter(user=request.user).exists()
            visitor_is_investor = InvestorProfile.objects.filter(user=request.user).exists()
            if not is_owner and not (visitor_is_student or visitor_is_investor):
                return Response(
                    {"detail": "Only the profile owner, a student, or an investor can track this interaction."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            target_field = "startup_profile"

        if not is_owner:
            ProfileEngagement.objects.create(
                **{target_field: profile},
                visitor=request.user,
                event_type=event_type,
            )
        return Response({"tracked": not is_owner}, status=status.HTTP_201_CREATED)


class StudentResumeOpenView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, student_id):
        profile = get_object_or_404(Student, pk=student_id)
        if InvestorProfile.objects.filter(user=request.user).exists():
            return Response(
                {"detail": "Investor accounts cannot access student resumes."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not profile.resume:
            return Response(
                {"detail": "No resume is available."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if profile.user_id != request.user.id:
            ProfileEngagement.objects.create(
                student_profile=profile,
                visitor=request.user,
                event_type="RESUME_OPEN",
            )
        return HttpResponseRedirect(request.build_absolute_uri(profile.resume.url))


class StudentApplicationWithdrawView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, application_id):
        application = get_object_or_404(
            JobApplication.objects.select_related("student__user", "job__startup"),
            pk=application_id,
        )
        if application.student.user_id != request.user.id:
            return Response(
                {"detail": "You can only withdraw your own application."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if application.status not in STUDENT_WITHDRAWABLE_STATUSES:
            return Response(
                {"status": "This application can no longer be withdrawn."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        transition_application(
            application,
            "WITHDRAWN",
            request.user,
            note="Application withdrawn by the student.",
        )
        return Response(JobApplicationSerializer(application).data)


def bookmark_profile_data(bookmark):
    if bookmark.startup_profile_id:
        profile = bookmark.startup_profile
        picture = profile.profile_picture
        return {
            "profile_type": "startup",
            "id": profile.id,
            "name": profile.name,
            "industry": profile.industry,
            "description": profile.description,
            "location": profile.location,
            "profile_picture": picture.url if picture else "",
            "url": f"/startups/{profile.id}/",
            "created_at": bookmark.created_at,
        }

    profile = bookmark.student_profile
    picture = profile.profile_picture
    return {
        "profile_type": "student",
        "id": profile.id,
        "name": str(profile),
        "course": profile.course,
        "year": profile.year,
        "college": profile.college,
        "city": profile.city,
        "country": profile.country,
        "bio": profile.bio,
        "profile_picture": picture.url if picture else "",
        "skills": [
            student_skill.skill.name
            for student_skill in profile.student_skills.all()
        ],
        "url": f"/students/{profile.id}/",
        "created_at": bookmark.created_at,
    }


class BookmarkListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if Student.objects.filter(user=request.user).exists():
            bookmarks = ProfileBookmark.objects.filter(
                owner=request.user,
                startup_profile__isnull=False,
            ).select_related("startup_profile")
        elif Startup.objects.filter(owner=request.user).exists():
            bookmarks = ProfileBookmark.objects.filter(
                owner=request.user,
                student_profile__isnull=False,
            ).select_related("student_profile").prefetch_related(
                "student_profile__student_skills__skill"
            )
        else:
            return Response(
                {"detail": "Bookmarks are available to student and startup accounts."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response([bookmark_profile_data(item) for item in bookmarks])


class BookmarkDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_bookmark_query(self, request, profile_type, profile_id):
        if profile_type == "startup":
            if not Student.objects.filter(user=request.user).exists():
                return None
            target = get_object_or_404(Startup, pk=profile_id)
            return ProfileBookmark.objects.filter(
                owner=request.user,
                startup_profile=target,
            )
        if profile_type == "student":
            if not Startup.objects.filter(owner=request.user).exists():
                return None
            target = get_object_or_404(Student, pk=profile_id)
            return ProfileBookmark.objects.filter(
                owner=request.user,
                student_profile=target,
            )
        return None

    def get(self, request, profile_type, profile_id):
        query = self.get_bookmark_query(request, profile_type, profile_id)
        if query is None:
            return Response(
                {"detail": "This profile type cannot be bookmarked by your account."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response({"bookmarked": query.exists()})

    def post(self, request, profile_type, profile_id):
        query = self.get_bookmark_query(request, profile_type, profile_id)
        if query is None:
            return Response(
                {"detail": "This profile type cannot be bookmarked by your account."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if query.exists():
            return Response({"bookmarked": True}, status=status.HTTP_200_OK)
        if profile_type == "startup":
            ProfileBookmark.objects.get_or_create(
                owner=request.user,
                startup_profile_id=profile_id,
            )
        else:
            ProfileBookmark.objects.get_or_create(
                owner=request.user,
                student_profile_id=profile_id,
            )
        return Response({"bookmarked": True}, status=status.HTTP_201_CREATED)

    def delete(self, request, profile_type, profile_id):
        query = self.get_bookmark_query(request, profile_type, profile_id)
        if query is None:
            return Response(
                {"detail": "This profile type cannot be bookmarked by your account."},
                status=status.HTTP_403_FORBIDDEN,
            )
        query.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlatformAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not has_platform_role(request.user):
            return Response(
                {"detail": "A Startly profile is required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        student = Student.objects.filter(user=request.user).first()
        if student:
            applications = JobApplication.objects.filter(student=student)
            engagement = ProfileEngagement.objects.filter(student_profile=student)
            status_counts = {
                row["status"]: row["count"]
                for row in applications.values("status").annotate(count=Count("id"))
            }
            status_labels = dict(JobApplication.STATUS_CHOICES)
            return Response({
                "role": "student",
                "metrics": [
                    {"label": "Applications", "value": applications.count()},
                    {"label": "In progress", "value": applications.filter(
                        status__in=("PENDING", "VIEWED", "UNDER_REVIEW", "SHORTLISTED")
                    ).count()},
                    {"label": "Accepted", "value": applications.filter(status="ACCEPTED").count()},
                    {"label": "Profile views", "value": engagement.filter(event_type="PROFILE_VIEW").count()},
                ],
                "application_statuses": [
                    {"label": status_labels[key], "value": status_counts.get(key, 0)}
                    for key, _ in JobApplication.STATUS_CHOICES
                ],
                "activity": page_series(applications, "applied_at"),
            })

        startup = Startup.objects.filter(owner=request.user).first()
        if startup:
            applications = JobApplication.objects.filter(job__startup=startup)
            engagement = ProfileEngagement.objects.filter(startup_profile=startup)
            status_counts = {
                row["status"]: row["count"]
                for row in applications.values("status").annotate(count=Count("id"))
            }
            status_labels = dict(JobApplication.STATUS_CHOICES)
            return Response({
                "role": "startup",
                "metrics": [
                    {"label": "Open roles", "value": startup.job_openings.filter(is_open=True).count()},
                    {"label": "Applications", "value": applications.count()},
                    {"label": "Profile views", "value": engagement.filter(event_type="PROFILE_VIEW").count()},
                    {"label": "Unique visitors", "value": engagement.filter(
                        event_type="PROFILE_VIEW", visitor__isnull=False
                    ).values("visitor_id").distinct().count()},
                ],
                "application_statuses": [
                    {"label": status_labels[key], "value": status_counts.get(key, 0)}
                    for key, _ in JobApplication.STATUS_CHOICES
                ],
                "activity": page_series(engagement, "occurred_at"),
            })

        investor = InvestorProfile.objects.get(user=request.user)
        visits = InvestorStartupVisit.objects.filter(investor=investor)
        shortlists = InvestorShortlistItem.objects.filter(investor=investor)
        return Response({
            "role": "investor",
            "metrics": [
                {"label": "Startups viewed", "value": visits.count()},
                {"label": "Unique startups", "value": visits.values(
                    "fundraising_profile_id"
                ).distinct().count()},
                {"label": "Shortlisted", "value": shortlists.count()},
            ],
            "application_statuses": [],
            "activity": page_series(visits, "visited_at"),
        })


class ProfileEngagementAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        student = Student.objects.filter(user=request.user).first()
        if student:
            events = ProfileEngagement.objects.filter(student_profile=student)
            return Response(self._stats(events, "student"))

        startup = Startup.objects.filter(owner=request.user).first()
        if startup:
            events = ProfileEngagement.objects.filter(startup_profile=startup)
            return Response(self._stats(events, "startup"))

        return Response(
            {"detail": "Profile engagement is available to student and startup owners."},
            status=status.HTTP_404_NOT_FOUND,
        )

    def _stats(self, events, role):
        event_counts = {
            row["event_type"]: row["count"]
            for row in events.values("event_type").annotate(count=Count("id"))
        }
        views = events.filter(event_type="PROFILE_VIEW")
        return {
            "role": role,
            "total_views": event_counts.get("PROFILE_VIEW", 0),
            "unique_viewers": views.filter(visitor__isnull=False)
                .values("visitor_id").distinct().count(),
            "github_clicks": event_counts.get("GITHUB_CLICK", 0),
            "linkedin_clicks": event_counts.get("LINKEDIN_CLICK", 0),
            "resume_opens": event_counts.get("RESUME_OPEN", 0),
            "website_clicks": event_counts.get("WEBSITE_CLICK", 0),
            "views_by_day": page_series(views, "occurred_at", days=14),
        }
