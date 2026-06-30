import io

import qrcode
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from accounts.permissions import CanAccessClinical
from audit.mixins import AuditRetrieveMixin
from audit.models import AuditLog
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
from patients.serializers import (
    AllergySerializer,
    ConsentSerializer,
    DocumentSerializer,
    EmergencyCardUpdateSerializer,
    ImmunizationSerializer,
    ObservationSerializer,
    PatientDetailSerializer,
    PatientDuplicateSerializer,
    PatientSerializer,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _find_duplicates(nom, prenom, date_naissance, cnib=None, telephone=None):
    """Cherche les patients potentiellement en doublon.

    Critères (OR) : même (nom+prénom+date_naissance) | même CNIB | même téléphone.
    Ignore les champs vides/nuls pour éviter les faux positifs.
    """
    q = Q()
    if nom and prenom and date_naissance:
        q |= Q(nom__iexact=nom, prenom__iexact=prenom, date_naissance=date_naissance)
    if cnib:
        q |= Q(cnib=cnib)
    if telephone:
        q |= Q(telephone=telephone)
    if not q:
        return Patient.objects.none()
    return Patient.objects.filter(q)


def _build_emergency_data(patient, card):
    """Assemble la vue vitale de la carte d'urgence depuis plusieurs modèles."""
    traitements = list(
        patient.encounters
        .values_list("prescriptions__medication", flat=True)
        .exclude(prescriptions__medication=None)
        .distinct()
    )
    return {
        "patient_uuid": str(patient.uuid),
        "nom": patient.nom,
        "prenom": patient.prenom,
        "blood_group": card.blood_group,
        "rhesus": card.rhesus,
        "allergies": [
            {
                "substance": a.substance,
                "severity": a.severity,
                "reaction": a.reaction,
            }
            for a in patient.allergies.all()
        ],
        "traitements_en_cours": traitements,
        "donneur_organes": patient.donneur_organes,
        "contact_urgence_nom": patient.contact_urgence_nom,
        "contact_urgence_tel": patient.contact_urgence_tel,
        "notes": card.notes,
        "updated_at": card.updated_at,
    }


# ---------------------------------------------------------------------------
# ViewSets
# ---------------------------------------------------------------------------

class PatientViewSet(AuditRetrieveMixin, viewsets.ModelViewSet):
    queryset = Patient.objects.all().order_by("nom", "prenom")
    permission_classes = [CanAccessClinical]
    audit_resource = "Patient"
    search_fields = ("nom", "prenom", "cnib", "telephone")
    filterset_fields = ("sexe",)

    def get_serializer_class(self):
        if self.action in ("retrieve", "summary"):
            return PatientDetailSerializer
        return PatientSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def create(self, request, *args, **kwargs):
        """Création avec détection de doublons.

        Si des patients similaires existent et que `force` n'est pas True,
        renvoie 409 avec la liste des candidats.
        """
        force_val = request.data.get("force", False)
        force = force_val is True or str(force_val).lower() in ("true", "1")

        duplicates = _find_duplicates(
            nom=request.data.get("nom", ""),
            prenom=request.data.get("prenom", ""),
            date_naissance=request.data.get("date_naissance"),
            cnib=request.data.get("cnib") or None,
            telephone=request.data.get("telephone", ""),
        )

        if duplicates.exists() and not force:
            return Response(
                {
                    "detail": (
                        "Des patients similaires existent déjà. "
                        "Ajoutez `force: true` pour créer quand même."
                    ),
                    "doublons": PatientDuplicateSerializer(duplicates, many=True).data,
                },
                status=status.HTTP_409_CONFLICT,
            )

        return super().create(request, *args, **kwargs)

    @action(detail=False, methods=["get"])
    def check_duplicates(self, request):
        """Contrôle préalable sans création.

        GET /api/patients/check_duplicates/?nom=&prenom=&date_naissance=
        Paramètres optionnels : cnib, telephone.
        """
        duplicates = _find_duplicates(
            nom=request.query_params.get("nom", ""),
            prenom=request.query_params.get("prenom", ""),
            date_naissance=request.query_params.get("date_naissance"),
            cnib=request.query_params.get("cnib") or None,
            telephone=request.query_params.get("telephone", ""),
        )
        return Response(PatientDuplicateSerializer(duplicates, many=True).data)

    @action(detail=True, methods=["get", "put", "patch"])
    def emergency_card(self, request, pk=None):
        """Carte d'urgence assemblée (GET) ou mise à jour (PUT/PATCH).

        GET  — renvoie groupe sanguin, allergies, traitements en cours,
               statut donneur et contact d'urgence.
        PUT/PATCH — modifie groupe sanguin, rhésus, notes, donneur,
                    contact d'urgence. Tous les champs sont optionnels
                    (même pour PUT, logique de patch partiel appliquée).
        """
        patient = self.get_object()
        card, _ = EmergencyCard.objects.get_or_create(patient=patient)

        if request.method == "GET":
            AuditLog.log(request.user, "READ", "EmergencyCard", patient.uuid, request)
            return Response(_build_emergency_data(patient, card))

        # PUT / PATCH — validation puis mise à jour des deux modèles
        serializer = EmergencyCardUpdateSerializer(
            data=request.data, partial=(request.method == "PATCH")
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        card_fields = ("blood_group", "rhesus", "notes")
        patient_fields = ("donneur_organes", "contact_urgence_nom", "contact_urgence_tel")

        card_changed = False
        for field in card_fields:
            if field in data:
                setattr(card, field, data[field])
                card_changed = True
        if card_changed:
            card.save()

        patient_changed = False
        for field in patient_fields:
            if field in data:
                setattr(patient, field, data[field])
                patient_changed = True
        if patient_changed:
            patient.save()

        AuditLog.log(request.user, "UPDATE", "EmergencyCard", patient.uuid, request)
        return Response(_build_emergency_data(patient, card))

    @action(detail=True, methods=["post"])
    def issue_card(self, request, pk=None):
        """Émet une nouvelle carte QR (désactive les anciennes)."""
        patient = self.get_object()
        patient.cards.update(active=False)
        card = PatientCard.objects.create(patient=patient)
        AuditLog.log(request.user, "ISSUE_CARD", "Patient", patient.uuid, request)
        image_url = request.build_absolute_uri(f"/api/cards/{card.card_uuid}/image")
        return Response(
            {
                "card_uuid": str(card.card_uuid),
                "issued_at": card.issued_at,
                "qr_image_url": image_url,
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"])
    def summary(self, request, pk=None):
        """Résumé automatique (approche par règles)."""
        patient = self.get_object()
        AuditLog.log(request.user, "SUMMARY", "Patient", patient.uuid, request)
        data = {
            "patient": PatientSerializer(patient).data,
            "allergies": AllergySerializer(patient.allergies.all(), many=True).data,
            "active_conditions": list(
                patient.encounters.values_list("conditions__label", flat=True)
                .filter(conditions__status="ACTIVE")
                .distinct()
            ),
            "current_medications": list(
                patient.encounters.values_list("prescriptions__medication", flat=True)
                .exclude(prescriptions__medication=None)
                .distinct()
            ),
            "last_encounters": list(
                patient.encounters.order_by("-date").values("date", "reason")[:5]
            ),
        }
        return Response(data)


class AllergyViewSet(viewsets.ModelViewSet):
    queryset = AllergyIntolerance.objects.all()
    serializer_class = AllergySerializer
    permission_classes = [CanAccessClinical]
    filterset_fields = ("patient",)


class ObservationViewSet(viewsets.ModelViewSet):
    queryset = Observation.objects.all()
    serializer_class = ObservationSerializer
    permission_classes = [CanAccessClinical]
    filterset_fields = ("patient", "code")


class ImmunizationViewSet(viewsets.ModelViewSet):
    queryset = Immunization.objects.all()
    serializer_class = ImmunizationSerializer
    permission_classes = [CanAccessClinical]
    filterset_fields = ("patient",)


class DocumentViewSet(viewsets.ModelViewSet):
    queryset = DocumentReference.objects.all()
    serializer_class = DocumentSerializer
    permission_classes = [CanAccessClinical]
    filterset_fields = ("patient", "status", "source")

    def perform_create(self, serializer):
        document = serializer.save(uploaded_by=self.request.user)
        # Déclenche l'OCR de façon asynchrone (Sprint 4).
        try:
            from ocr.tasks import process_document

            process_document.delay(document.id)
        except Exception:
            # Broker indisponible en développement : on ignore silencieusement.
            pass


class ConsentViewSet(viewsets.ModelViewSet):
    queryset = Consent.objects.all()
    serializer_class = ConsentSerializer
    permission_classes = [CanAccessClinical]
    filterset_fields = ("patient", "granted")


# ---------------------------------------------------------------------------
# Vues fonctionnelles
# ---------------------------------------------------------------------------

@api_view(["GET"])
@permission_classes([CanAccessClinical])
def resolve_card(request, card_uuid):
    """Résout un scan de carte QR (card_uuid) vers le dossier patient complet."""
    card = get_object_or_404(PatientCard, card_uuid=card_uuid, active=True)
    AuditLog.log(request.user, "RESOLVE_CARD", "Patient", card.patient.uuid, request)
    return Response(PatientDetailSerializer(card.patient).data)


@api_view(["GET"])
@permission_classes([CanAccessClinical])
def resolve_card_emergency(request, card_uuid):
    """Accès d'urgence par scan : renvoie UNIQUEMENT la carte d'urgence.

    Journalise l'action "EMERGENCY_ACCESS" dans AuditLog.

    TODO (Phase ultérieure) : étudier un mode « bris de glace » permettant
    à un secouriste sans compte MOCARTE d'accéder à la carte d'urgence
    (authentification allégée + journalisation renforcée + consentement patient).
    """
    card = get_object_or_404(PatientCard, card_uuid=card_uuid, active=True)
    patient = card.patient
    emergency, _ = EmergencyCard.objects.get_or_create(patient=patient)
    AuditLog.log(request.user, "EMERGENCY_ACCESS", "EmergencyCard", patient.uuid, request)
    return Response(_build_emergency_data(patient, emergency))


@api_view(["GET"])
@permission_classes([CanAccessClinical])
def card_image(request, card_uuid):
    """Renvoie l'image PNG du QR code encodant le card_uuid de la carte active."""
    card = get_object_or_404(PatientCard, card_uuid=card_uuid, active=True)
    AuditLog.log(request.user, "QR_IMAGE", "PatientCard", card.patient.uuid, request)

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(str(card.card_uuid))
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return HttpResponse(buf.getvalue(), content_type="image/png")
