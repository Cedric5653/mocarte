import uuid

from django.db import models


class OrgType(models.TextChoices):
    CSPS = "CSPS", "CSPS"
    CMA = "CMA", "CMA"
    CHR = "CHR", "CHR"
    CHU = "CHU", "CHU"
    CLINIC = "CLINIC", "Clinique privée"
    CABINET = "CABINET", "Cabinet de soins"
    LAB = "LAB", "Laboratoire"


class Organization(models.Model):
    """Structure de santé. Ressource FHIR Organization."""

    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=200)
    type = models.CharField(max_length=20, choices=OrgType.choices)
    region = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=120, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
