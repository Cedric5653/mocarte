from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role, User
from accounts.permissions import IsAdminOrStructureAdmin
from accounts.serializers import UserSerializer


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by("id")
    serializer_class = UserSerializer
    permission_classes = [IsAdminOrStructureAdmin]
    search_fields = ("username", "first_name", "last_name", "email")
    filterset_fields = ("role", "organization", "is_active")

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        # Un administrateur de structure ne gère que les comptes de sa structure.
        if user.role == Role.STRUCTURE_ADMIN and user.organization_id:
            return qs.filter(organization_id=user.organization_id)
        return qs


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)
