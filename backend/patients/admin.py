from django.contrib import admin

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


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("nom", "prenom", "sexe", "date_naissance", "cnib", "telephone")
    search_fields = ("nom", "prenom", "cnib", "telephone")


admin.site.register(AllergyIntolerance)
admin.site.register(Observation)
admin.site.register(Immunization)
admin.site.register(EmergencyCard)
admin.site.register(DocumentReference)
admin.site.register(Consent)
admin.site.register(PatientCard)
