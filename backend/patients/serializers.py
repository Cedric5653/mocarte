from rest_framework import serializers

from patients.models import (
    AllergyIntolerance,
    Consent,
    DocumentReference,
    EmergencyCard,
    Immunization,
    Observation,
    Patient,
    PatientCard,
)


class AllergySerializer(serializers.ModelSerializer):
    class Meta:
        model = AllergyIntolerance
        fields = "__all__"


class AllergyVitalSerializer(serializers.ModelSerializer):
    """Sérialiseur léger pour l'affichage des allergies dans la carte d'urgence."""

    class Meta:
        model = AllergyIntolerance
        fields = ("substance", "severity", "reaction")


class EmergencyCardUpdateSerializer(serializers.Serializer):
    """Validation des champs modifiables via PUT/PATCH de la carte d'urgence."""

    blood_group = serializers.CharField(max_length=4, required=False, allow_blank=True)
    rhesus = serializers.CharField(max_length=3, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    donneur_organes = serializers.BooleanField(required=False)
    contact_urgence_nom = serializers.CharField(max_length=120, required=False, allow_blank=True)
    contact_urgence_tel = serializers.CharField(max_length=20, required=False, allow_blank=True)


class ObservationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Observation
        fields = "__all__"


class ImmunizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Immunization
        fields = "__all__"


class EmergencyCardSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmergencyCard
        fields = "__all__"


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentReference
        fields = "__all__"
        read_only_fields = ("extracted_text", "status", "created_at")


class ConsentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Consent
        fields = "__all__"


class PatientCardSerializer(serializers.ModelSerializer):
    class Meta:
        model = PatientCard
        fields = ("id", "patient", "card_uuid", "issued_at", "active")
        read_only_fields = ("card_uuid", "issued_at")


class PatientDuplicateSerializer(serializers.ModelSerializer):
    """Sérialiseur léger pour la réponse 409 (candidats doublons)."""

    class Meta:
        model = Patient
        fields = ("id", "uuid", "nom", "prenom", "date_naissance", "telephone", "cnib")
        read_only_fields = fields


class PatientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = "__all__"
        read_only_fields = ("id", "uuid", "created_by", "created_at", "updated_at")


class PatientDetailSerializer(PatientSerializer):
    """Dossier complet : patient + sous-ressources cliniques."""

    allergies = AllergySerializer(many=True, read_only=True)
    observations = ObservationSerializer(many=True, read_only=True)
    immunizations = ImmunizationSerializer(many=True, read_only=True)
    emergency_card = EmergencyCardSerializer(read_only=True)
    cards = PatientCardSerializer(many=True, read_only=True)
