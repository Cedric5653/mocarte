from django.contrib import admin

from audit.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "user", "action", "resource_type", "resource_uuid")
    list_filter = ("action", "resource_type")
    readonly_fields = [f.name for f in AuditLog._meta.fields]
