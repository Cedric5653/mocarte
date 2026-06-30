from rest_framework import serializers

from encounters.models import Condition, Encounter, MedicationRequest


class ConditionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Condition
        fields = "__all__"


class MedicationRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicationRequest
        fields = "__all__"


class EncounterSerializer(serializers.ModelSerializer):
    conditions = ConditionSerializer(many=True, read_only=True)
    prescriptions = MedicationRequestSerializer(many=True, read_only=True)

    class Meta:
        model = Encounter
        fields = "__all__"
        read_only_fields = ("id", "uuid", "created_at")
