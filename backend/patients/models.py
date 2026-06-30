import uuid

from django.conf import settings
from django.db import models


class Sexe(models.TextChoices):
    M = "M", "Masculin"
    F = "F", "Féminin"
    U = "U", "Indéterminé"


class Patient(models.Model):
    """Ressource FHIR Patient."""

    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    cnib = models.CharField("N° CNIB", max_length=32, unique=True, null=True, blank=True)
    nom = models.CharField(max_length=120)
    prenom = models.CharField(max_length=120)
    sexe = models.CharField(max_length=1, choices=Sexe.choices)
    date_naissance = models.DateField()
    telephone = models.CharField(max_length=20, blank=True)
    adresse = models.CharField(max_length=255, blank=True)
    contact_urgence_nom = models.CharField(max_length=120, blank=True)
    contact_urgence_tel = models.CharField(max_length=20, blank=True)
    donneur_organes = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True, on_delete=models.SET_NULL, related_name="patients_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["nom", "prenom", "date_naissance"])]

    def __str__(self):
        return f"{self.nom} {self.prenom}"


class AllergyIntolerance(models.Model):
    """Ressource FHIR AllergyIntolerance."""

    class Severity(models.TextChoices):
        LOW = "LOW", "Légère"
        MODERATE = "MODERATE", "Modérée"
        HIGH = "HIGH", "Sévère"

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="allergies")
    substance = models.CharField(max_length=200)
    severity = models.CharField(max_length=10, choices=Severity.choices, default=Severity.MODERATE)
    reaction = models.CharField(max_length=255, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.substance} ({self.get_severity_display()})"


class Observation(models.Model):
    """Ressource FHIR Observation (groupe sanguin, constantes...)."""

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="observations")
    code = models.CharField(max_length=60, help_text="ex: blood_group, rhesus, blood_pressure")
    value = models.CharField(max_length=120)
    unit = models.CharField(max_length=30, blank=True)
    observed_at = models.DateTimeField(auto_now_add=True)


class Immunization(models.Model):
    """Ressource FHIR Immunization (vaccination)."""

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="immunizations")
    vaccine = models.CharField(max_length=120)
    date = models.DateField()
    dose = models.CharField(max_length=40, blank=True)


class EmergencyCard(models.Model):
    """Carte d'urgence (résumé). Ressource FHIR Composition. Une par patient."""

    patient = models.OneToOneField(Patient, on_delete=models.CASCADE, related_name="emergency_card")
    blood_group = models.CharField(max_length=4, blank=True, help_text="A, B, AB, O")
    rhesus = models.CharField(max_length=3, blank=True, help_text="+ ou -")
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class DocumentReference(models.Model):
    """Carnet/ordonnance scanné. Ressource FHIR DocumentReference."""

    class Source(models.TextChoices):
        UPLOAD = "UPLOAD", "Téléversé"
        OCR = "OCR", "Numérisé (OCR)"

    class Status(models.TextChoices):
        PENDING = "PENDING", "À valider"
        VALIDATED = "VALIDATED", "Validé"
        REJECTED = "REJECTED", "Rejeté"

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="documents")
    file = models.FileField(upload_to="documents/%Y/%m/")
    doc_type = models.CharField(max_length=80, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.UPLOAD)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    extracted_text = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True)


class Consent(models.Model):
    """Consentement de partage. Ressource FHIR Consent."""

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="consents")
    scope = models.CharField(max_length=120, default="cross-structure-sharing")
    authorized_organizations = models.ManyToManyField(
        "organizations.Organization", blank=True, related_name="consents"
    )
    granted = models.BooleanField(default=True)
    recorded_at = models.DateTimeField(auto_now_add=True)


class PatientCard(models.Model):
    """Carte à QR code émise. Le QR encode `card_uuid`, jamais les données médicales."""

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="cards")
    card_uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    issued_at = models.DateTimeField(auto_now_add=True)
    active = models.BooleanField(default=True)

    def __str__(self):
        return f"Carte {self.card_uuid} — {self.patient}"
