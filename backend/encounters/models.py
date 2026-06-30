import uuid

from django.conf import settings
from django.db import models


class Encounter(models.Model):
    """Ressource FHIR Encounter (consultation)."""

    class Status(models.TextChoices):
        IN_PROGRESS = "IN_PROGRESS", "En cours"
        FINISHED = "FINISHED", "Terminée"
        CANCELLED = "CANCELLED", "Annulée"

    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    patient = models.ForeignKey(
        "patients.Patient", on_delete=models.CASCADE, related_name="encounters"
    )
    practitioner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="encounters"
    )
    organization = models.ForeignKey(
        "organizations.Organization", null=True, on_delete=models.SET_NULL
    )
    date = models.DateTimeField()
    reason = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IN_PROGRESS)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-date",)


class Condition(models.Model):
    """Ressource FHIR Condition (diagnostic)."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Actif"
        RESOLVED = "RESOLVED", "Résolu"

    encounter = models.ForeignKey(Encounter, on_delete=models.CASCADE, related_name="conditions")
    code = models.CharField(max_length=40, blank=True, help_text="CIM-10 (ultérieur)")
    label = models.CharField(max_length=255)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    recorded_at = models.DateTimeField(auto_now_add=True)


class MedicationRequest(models.Model):
    """Ressource FHIR MedicationRequest (prescription)."""

    encounter = models.ForeignKey(Encounter, on_delete=models.CASCADE, related_name="prescriptions")
    medication = models.CharField(max_length=200)
    dosage = models.CharField(max_length=200, blank=True)
    duration = models.CharField(max_length=120, blank=True)
    prescribed_at = models.DateTimeField(auto_now_add=True)
