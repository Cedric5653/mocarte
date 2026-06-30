from audit.models import AuditLog


class AuditRetrieveMixin:
    """Mixin pour ViewSet : journalise la lecture d'un objet (retrieve)."""

    audit_resource = "Resource"

    def retrieve(self, request, *args, **kwargs):
        response = super().retrieve(request, *args, **kwargs)
        obj = self.get_object()
        AuditLog.log(
            request.user, "READ", self.audit_resource, getattr(obj, "uuid", obj.pk), request
        )
        return response
