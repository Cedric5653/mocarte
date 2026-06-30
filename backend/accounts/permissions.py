from rest_framework.permissions import BasePermission

from accounts.models import Role

# Rôles autorisés à accéder aux données cliniques d'un patient.
CLINICAL_ROLES = {
    Role.PRACTITIONER,
    Role.MIDWIFE_NURSE,
    Role.LAB,
    Role.STRUCTURE_ADMIN,
    Role.ADMIN,
}


def _has_role(user, roles):
    return bool(user and user.is_authenticated and user.role in roles)


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return _has_role(request.user, {Role.ADMIN})


class IsAdminOrStructureAdmin(BasePermission):
    def has_permission(self, request, view):
        return _has_role(request.user, {Role.ADMIN, Role.STRUCTURE_ADMIN})


class CanAccessClinical(BasePermission):
    """Accès aux données cliniques réservé au personnel soignant.

    TODO (Sprint 2+): faire respecter le consentement du patient pour le
    partage entre structures (modèle patients.Consent).
    """

    def has_permission(self, request, view):
        return _has_role(request.user, CLINICAL_ROLES)
