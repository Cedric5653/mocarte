from rest_framework import viewsets

from accounts.permissions import IsAdminOrStructureAdmin
from audit.models import AuditLog
from audit.serializers import AuditLogSerializer


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AuditLog.objects.all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdminOrStructureAdmin]
    filterset_fields = ("user", "action", "resource_type")
    search_fields = ("resource_uuid", "organization")
