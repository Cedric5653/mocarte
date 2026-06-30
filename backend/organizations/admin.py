from django.contrib import admin

from organizations.models import Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "type", "city", "region", "is_active")
    list_filter = ("type", "region", "is_active")
    search_fields = ("name", "city")
