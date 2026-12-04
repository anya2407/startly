from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import (
    FundraisingTeamMember,
    ProductShowcase,
    StartupAchievement,
    FundraisingDocument,
)

admin.site.register(FundraisingTeamMember)
admin.site.register(ProductShowcase)
admin.site.register(StartupAchievement)


@admin.register(FundraisingDocument)
class FundraisingDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "profile", "document_type", "visibility", "uploaded_at")
    fields = (
        "profile", "title", "document_type", "visibility",
        "uploaded_at", "secure_download",
    )
    readonly_fields = ("uploaded_at", "secure_download")

    def has_add_permission(self, request):
        return False

    def secure_download(self, obj):
        if not obj or not obj.pk:
            return "Save the document before downloading."
        url = reverse("fundraising-document-download", args=[obj.pk])
        return format_html('<a href="{}">Open secure download</a>', url)

    secure_download.short_description = "Uploaded file"
