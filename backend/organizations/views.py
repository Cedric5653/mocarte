from rest_framework import viewsets

from accounts.permissions import IsAdminOrStructureAdmin
from organizations.models import Organization
from organizations.serializers import OrganizationSerializer


class OrganizationViewSet(viewsets.ModelViewSet):
    queryset = Organization.objects.all().order_by("name")
    serializer_class = OrganizationSerializer
    permission_classes = [IsAdminOrStructureAdmin]
    search_fields = ("name", "city", "region")
    filterset_fields = ("type", "region", "is_active")
