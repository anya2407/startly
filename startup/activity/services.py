import logging
import smtplib

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from investors.models import InvestorProfile
from startups.models import Startup

from .models import ApplicationStatusHistory, Notification


logger = logging.getLogger(__name__)

ALLOWED_APPLICATION_TRANSITIONS = {
    "PENDING": {"VIEWED", "UNDER_REVIEW", "SHORTLISTED", "ACCEPTED", "REJECTED"},
    "VIEWED": {"UNDER_REVIEW", "SHORTLISTED", "ACCEPTED", "REJECTED"},
    "UNDER_REVIEW": {"SHORTLISTED", "ACCEPTED", "REJECTED"},
    "SHORTLISTED": {"UNDER_REVIEW", "ACCEPTED", "REJECTED"},
}
STUDENT_WITHDRAWABLE_STATUSES = {
    "PENDING", "VIEWED", "UNDER_REVIEW", "SHORTLISTED"
}
STATUS_TITLES = {
    "PENDING": "Application submitted",
    "VIEWED": "Your application was viewed",
    "UNDER_REVIEW": "Your application is under review",
    "SHORTLISTED": "You have been shortlisted",
    "ACCEPTED": "Your application was accepted",
    "REJECTED": "Your application was declined",
    "WITHDRAWN": "An application was withdrawn",
}


def send_notification_email(notification_id):
    try:
        notification = Notification.objects.select_related("recipient").get(
            pk=notification_id
        )
    except Notification.DoesNotExist:
        return

    recipient_email = notification.recipient.email
    if not recipient_email:
        notification.email_status = "SKIPPED"
        notification.save(update_fields=["email_status"])
        return

    message = notification.message
    if notification.url:
        message = f"{message}\n\nOpen in Startly: {notification.url}"

    try:
        sent = send_mail(
            subject=f"Startly: {notification.title}",
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=False,
        )
    except (OSError, smtplib.SMTPException) as error:
        logger.exception("Could not send Startly notification email %s", notification_id)
        notification.email_status = "FAILED"
        notification.email_error = str(error)[:255]
        notification.save(update_fields=["email_status", "email_error"])
        return

    if sent:
        notification.email_status = "SENT"
        notification.email_sent_at = timezone.now()
        notification.email_error = ""
    else:
        notification.email_status = "FAILED"
        notification.email_error = "The email backend did not send the message."
    notification.save(
        update_fields=["email_status", "email_sent_at", "email_error"]
    )


def create_notification(
    recipient,
    title,
    message,
    category,
    url="",
    event_key=None,
    send_email=True,
):
    can_email = bool(send_email and recipient.email)
    defaults = {
        "recipient": recipient,
        "title": title,
        "message": message,
        "category": category,
        "url": url,
        "email_status": "PENDING" if can_email else "SKIPPED",
    }
    if event_key:
        notification, created = Notification.objects.get_or_create(
            event_key=event_key,
            defaults=defaults,
        )
    else:
        notification = Notification.objects.create(**defaults)
        created = True

    if created and can_email:
        transaction.on_commit(
            lambda notification_id=notification.pk: send_notification_email(
                notification_id
            )
        )
    return notification


@transaction.atomic
def record_application_status(application, status_value, changed_by, note=""):
    history = ApplicationStatusHistory.objects.create(
        application=application,
        status=status_value,
        changed_by=changed_by,
        note=note,
    )
    student_user = application.student.user
    startup_owner = application.job.startup.owner
    event_suffix = f"application:{application.pk}:status:{history.pk}"

    if status_value == "PENDING":
        create_notification(
            recipient=student_user,
            title=STATUS_TITLES[status_value],
            message=f"Your application for {application.job.title} at "
                    f"{application.job.startup.name} was submitted.",
            category="APPLICATION",
            url="/student/",
            event_key=f"{event_suffix}:student",
        )
        create_notification(
            recipient=startup_owner,
            title="New application received",
            message=f"{application.applicant_name or student_user.get_full_name()} "
                    f"applied for {application.job.title}.",
            category="APPLICATION",
            url=f"/startup/{application.job.startup_id}/applications/",
            event_key=f"{event_suffix}:startup",
        )
    elif status_value == "WITHDRAWN":
        create_notification(
            recipient=startup_owner,
            title=STATUS_TITLES[status_value],
            message=f"{student_user.get_full_name() or student_user.username} "
                    f"withdrew their application for {application.job.title}.",
            category="APPLICATION",
            url=f"/startup/{application.job.startup_id}/applications/",
            event_key=f"{event_suffix}:startup",
        )
    else:
        create_notification(
            recipient=student_user,
            title=STATUS_TITLES[status_value],
            message=f"Your application for {application.job.title} at "
                    f"{application.job.startup.name} is now "
                    f"{status_value.replace('_', ' ').lower()}.",
            category="APPLICATION",
            url="/student/",
            event_key=f"{event_suffix}:student",
            send_email=status_value != "VIEWED",
        )
    return history


@transaction.atomic
def transition_application(application, new_status, changed_by, note=""):
    allowed = ALLOWED_APPLICATION_TRANSITIONS.get(application.status, set())
    student_withdrawing = (
        new_status == "WITHDRAWN"
        and changed_by.pk == application.student.user_id
        and application.status in STUDENT_WITHDRAWABLE_STATUSES
    )
    if new_status not in allowed and not student_withdrawing:
        raise ValidationError({
            "status": f"Cannot change application from {application.status} to {new_status}."
        })

    application.status = new_status
    application.save(update_fields=["status", "updated_at"])
    return record_application_status(
        application,
        new_status,
        changed_by,
        note=note,
    )


def mark_application_viewed(application, viewer):
    if application.status != "PENDING":
        return None
    return transition_application(
        application,
        "VIEWED",
        viewer,
        note="Application opened by the startup.",
    )


def record_profile_view(profile, visitor):
    profile_owner_id = (
        profile.user_id if hasattr(profile, "user_id") else profile.owner_id
    )
    if profile_owner_id == visitor.id:
        return None

    from .models import ProfileEngagement

    if isinstance(profile, Startup):
        event = ProfileEngagement.objects.create(
            startup_profile=profile,
            visitor=visitor,
            event_type="PROFILE_VIEW",
        )
        investor = InvestorProfile.objects.filter(user=visitor).first()
        role_name = "Investor" if investor else "Visitor"
        visitor_name = (
            (investor.organization_name or investor.full_name)
            if investor
            else visitor.get_full_name() or visitor.username
        )
        message = f"{role_name} {visitor_name} viewed your startup profile."
    else:
        event = ProfileEngagement.objects.create(
            student_profile=profile,
            visitor=visitor,
            event_type="PROFILE_VIEW",
        )
        try:
            startup = Startup.objects.get(owner=visitor)
        except Startup.DoesNotExist:
            startup = None
        visitor_name = startup.name if startup else visitor.get_full_name() or visitor.username
        message = f"{visitor_name} viewed your student profile."

    day_key = timezone.localdate().isoformat()
    profile_owner = profile.user if hasattr(profile, "user_id") else profile.owner
    create_notification(
        recipient=profile_owner,
        title="Profile activity",
        message=message,
        category="PROFILE",
        url="/profile-engagement/",
        event_key=(
            f"profile-view:{profile._meta.label_lower}:{profile.pk}:"
            f"{visitor.id}:{day_key}"
        ),
        send_email=False,
    )
    return event
