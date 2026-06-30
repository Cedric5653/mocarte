from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """Journal d'accès. Ressource FHIR AuditEvent."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="audit_logs"
    )
    action = models.CharField(max_length=40)
    resource_type = models.CharField(max_length=60)
    resource_uuid = models.CharField(max_length=64, blank=True)
    organization = models.CharField(max_length=200, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-timestamp",)

    @classmethod
    def log(cls, user, action, resource_type, resource_uuid=None, request=None):
        """Enregistre une entrée d'audit (à appeler sur tout accès à un dossier)."""
        ip = request.META.get("REMOTE_ADDR") if request is not None else None
        org = getattr(getattr(user, "organization", None), "name", "") or ""
        cls.objects.create(
            user=user if getattr(user, "is_authenticated", False) else None,
            action=action,
            resource_type=resource_type,
            resource_uuid=str(resource_uuid or ""),
            organization=org,
            ip=ip,
        )
