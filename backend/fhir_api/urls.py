from django.urls import path

from fhir_api import views

urlpatterns = [
    path("metadata", views.capability_statement, name="fhir_metadata"),
    path("Patient/<uuid:patient_id>/$everything", views.patient_everything, name="fhir_patient_everything"),
    path("Patient/<uuid:patient_id>", views.patient_read, name="fhir_patient_read"),
]
