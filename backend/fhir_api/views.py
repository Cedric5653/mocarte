"""Points d'entrée FHIR R4 (lecture) — sous /api/fhir/."""

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.permissions import CanAccessClinical
from audit.models import AuditLog
from fhir_api.mappers import patient_record_resources, patient_to_fhir, searchset_bundle
from patients.models import Patient

FHIR_JSON = "application/fhir+json"


def fhir_response(data, http_status=status.HTTP_200_OK):
    return Response(data, status=http_status, content_type=FHIR_JSON)


def operation_outcome(http_status, code, message):
    """Erreur au format FHIR (OperationOutcome) plutôt qu'en JSON libre."""
    return fhir_response(
        {
            "resourceType": "OperationOutcome",
            "issue": [{"severity": "error", "code": code, "diagnostics": message}],
        },
        http_status,
    )


def _get_patient(patient_id):
    return Patient.objects.filter(uuid=patient_id).first()


@api_view(["GET"])
@permission_classes([AllowAny])
def capability_statement(request):
    """GET /api/fhir/metadata — ce que ce serveur sait faire (public, sans donnée patient)."""
    return fhir_response({
        "resourceType": "CapabilityStatement",
        "status": "active",
        "date": "2026-12-02",
        "kind": "instance",
        "software": {"name": "MOCARTE"},
        "implementation": {
            "description": "MOCARTE — carnet de santé numérique (projet LAFI LA VIIM)",
            "url": request.build_absolute_uri("/api/fhir"),
        },
        "fhirVersion": "4.0.1",
        "format": ["json"],
        "rest": [{
            "mode": "server",
            "security": {"description": "Jeton JWT (Authorization: Bearer). Accès réservé au personnel soignant."},
            "resource": [{
                "type": "Patient",
                "interaction": [{"code": "read"}],
                "operation": [{
                    "name": "everything",
                    "definition": "http://hl7.org/fhir/OperationDefinition/Patient-everything",
                }],
            }],
        }],
    })


@api_view(["GET"])
@permission_classes([CanAccessClinical])
def patient_read(request, patient_id):
    """GET /api/fhir/Patient/{uuid} — la ressource Patient seule."""
    patient = _get_patient(patient_id)
    if patient is None:
        return operation_outcome(status.HTTP_404_NOT_FOUND, "not-found", f"Patient/{patient_id} introuvable")
    AuditLog.log(request.user, "FHIR_READ", "Patient", patient.uuid, request)
    return fhir_response(patient_to_fhir(patient))


@api_view(["GET"])
@permission_classes([CanAccessClinical])
def patient_everything(request, patient_id):
    """GET /api/fhir/Patient/{uuid}/$everything — tout le dossier, en Bundle FHIR."""
    patient = _get_patient(patient_id)
    if patient is None:
        return operation_outcome(status.HTTP_404_NOT_FOUND, "not-found", f"Patient/{patient_id} introuvable")
    AuditLog.log(request.user, "FHIR_EXPORT", "Patient", patient.uuid, request)

    base = request.build_absolute_uri("/api/fhir").rstrip("/")
    bundle = searchset_bundle(
        patient_record_resources(patient),
        lambda resource_type, resource_id: f"{base}/{resource_type}/{resource_id}",
    )
    return fhir_response(bundle)
