from rest_framework import viewsets

from accounts.permissions import CanAccessClinical
from encounters.alerts import check_prescription_alerts
from encounters.models import Condition, Encounter, MedicationRequest
from encounters.serializers import (
    ConditionSerializer,
    EncounterSerializer,
    MedicationRequestSerializer,
)


class EncounterViewSet(viewsets.ModelViewSet):
    queryset = Encounter.objects.all()
    serializer_class = EncounterSerializer
    permission_classes = [CanAccessClinical]
    filterset_fields = ("patient", "practitioner", "organization", "status")

    def perform_create(self, serializer):
        serializer.save(practitioner=self.request.user)


class ConditionViewSet(viewsets.ModelViewSet):
    queryset = Condition.objects.all()
    serializer_class = ConditionSerializer
    permission_classes = [CanAccessClinical]
    filterset_fields = ("encounter", "status")


class MedicationRequestViewSet(viewsets.ModelViewSet):
    queryset = MedicationRequest.objects.all()
    serializer_class = MedicationRequestSerializer
    permission_classes = [CanAccessClinical]
    filterset_fields = ("encounter",)

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        # Calcule et renvoie les alertes (allergies, interactions, doublons).
        instance = MedicationRequest.objects.get(pk=response.data["id"])
        patient = instance.encounter.patient
        response.data["alerts"] = check_prescription_alerts(patient, instance.medication)
        return response
