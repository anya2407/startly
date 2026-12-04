from django.contrib import admin

from .models import (
    InvestmentApproach,
    InvestmentCapacity,
    InvestmentPreferences,
    InvestorPortfolioEntry,
    InvestorProfile,
)

admin.site.register(InvestmentPreferences)
admin.site.register(InvestmentCapacity)
admin.site.register(InvestorPortfolioEntry)
admin.site.register(InvestmentApproach)


@admin.register(InvestorProfile)
class InvestorProfileAdmin(admin.ModelAdmin):
    list_display = (
        "full_name",
        "organization_name",
        "investor_type",
        "account_status",
        "visibility",
    )
    list_filter = ("account_status", "visibility", "investor_type")
    search_fields = ("full_name", "organization_name", "user__username", "user__email")
    fields = (
        "user",
        "category",
        "investor_type",
        "full_name",
        "organization_name",
        "account_status",
        "visibility",
    )
    readonly_fields = ("user",)
