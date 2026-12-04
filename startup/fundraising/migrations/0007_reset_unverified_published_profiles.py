from django.db import migrations


def reset_unverified_published_profiles(apps, schema_editor):
    Profile = apps.get_model("fundraising", "FundraisingProfile")
    Profile.objects.filter(
        status="PUBLISHED",
        approved_at__isnull=True,
    ).update(status="DRAFT")


class Migration(migrations.Migration):

    dependencies = [
        ("fundraising", "0006_fundraisingteammember_public_consent_and_more"),
    ]

    operations = [
        migrations.RunPython(
            reset_unverified_published_profiles,
            migrations.RunPython.noop,
        ),
    ]
