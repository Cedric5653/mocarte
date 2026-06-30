import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.TextChoices):
    ADMIN = "ADMIN", "Super-administrateur"
    STRUCTURE_ADMIN = "STRUCTURE_ADMIN", "Administrateur de structure"
    PRACTITIONER = "PRACTITIONER", "Médecin / soignant"
    MIDWIFE_NURSE = "MIDWIFE_NURSE", "Sage-femme / infirmier"
    LAB = "LAB", "Laborantin / biologiste"
    AUTHORITY = "AUTHORITY", "Autorité sanitaire"
    PATIENT = "PATIENT", "Patient"


class User(AbstractUser):
    """Compte utilisateur. Pour le personnel, correspond à une ressource FHIR Practitioner."""

    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PRACTITIONER)
    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="members",
    )
    profession = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=20, blank=True)

    @property
    def is_clinical(self):
        return self.role in {Role.PRACTITIONER, Role.MIDWIFE_NURSE, Role.LAB}

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"
