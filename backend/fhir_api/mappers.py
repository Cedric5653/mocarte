"""Conversion des modèles MOCARTE en ressources HL7 FHIR R4.

Les fonctions de ce module sont pures : elles reçoivent des objets Django et
renvoient des dictionnaires JSON FHIR. Elles ne touchent ni à la base ni à la
requête HTTP, ce qui les rend faciles à tester et à réutiliser (API REST,
export vers un serveur HAPI FHIR, futur pont OpenMRS / ENDOS-BF).

Les références entre ressources passent par un « résolveur » `ref(type, id)`
fourni par l'appelant :
  - API REST          -> "Patient/<id>"     (référence relative)
  - bundle transaction -> "urn:uuid:<id>"   (résolue par le serveur cible)
"""

import uuid
from html import escape

# Espace de noms des identifiants MOCARTE.
# À remplacer par les URI officielles dès qu'elles seront définies au niveau national.
SYSTEM_PREFIX = "urn:mocarte:sid"
SYSTEM_PATIENT = f"{SYSTEM_PREFIX}:patient"
SYSTEM_CNIB = f"{SYSTEM_PREFIX}:cnib"

# Systèmes de codage standard.
LOINC = "http://loinc.org"
ICD10 = "http://hl7.org/fhir/sid/icd-10"
V3_ACT_CODE = "http://terminology.hl7.org/CodeSystem/v3-ActCode"
V2_CONTACT_ROLE = "http://terminology.hl7.org/CodeSystem/v2-0131"
OBS_CATEGORY = "http://terminology.hl7.org/CodeSystem/observation-category"
CONDITION_CLINICAL = "http://terminology.hl7.org/CodeSystem/condition-clinical"
ALLERGY_CLINICAL = "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical"

# Espace de noms des UUID déterministes (ressources sans uuid propre en base).
_NAMESPACE = uuid.UUID("6f1c7a1e-3b8e-4f0c-9a51-6d2a4c8b0e11")

GENDER = {"M": "male", "F": "female", "U": "unknown"}
ENCOUNTER_STATUS = {"IN_PROGRESS": "in-progress", "FINISHED": "finished", "CANCELLED": "cancelled"}
CONDITION_STATUS = {"ACTIVE": "active", "RESOLVED": "resolved"}
ALLERGY_REACTION_SEVERITY = {"LOW": "mild", "MODERATE": "moderate", "HIGH": "severe"}
ALLERGY_CRITICALITY = {"LOW": "low", "HIGH": "high"}  # « modérée » n'a pas d'équivalent

# Observations connues -> code LOINC + catégorie.
OBSERVATION_CODES = {
    "blood_group": ("883-9", "ABO group [Type] in Blood", "laboratory"),
    "rhesus": ("10331-7", "Rh [Type] in Blood", "laboratory"),
    "blood_pressure": ("85354-9", "Blood pressure panel with all children optional", "vital-signs"),
    "weight": ("29463-7", "Body weight", "vital-signs"),
    "height": ("8302-2", "Body height", "vital-signs"),
    "temperature": ("8310-5", "Body temperature", "vital-signs"),
}


def fhir_id(obj, label=None):
    """Identifiant FHIR stable d'un objet : son uuid, sinon un UUID déterministe."""
    value = getattr(obj, "uuid", None)
    if value:
        return str(value)
    label = label or obj._meta.label_lower
    return str(uuid.uuid5(_NAMESPACE, f"{label}:{obj.pk}"))


def relative_ref(resource_type, resource_id):
    return f"{resource_type}/{resource_id}"


def _dt(value):
    """Date/heure ISO 8601 avec fuseau (exigé par FHIR pour dateTime précis)."""
    return value.isoformat() if value else None


def _narrative(*parts):
    """Résumé lisible (narratif FHIR « generated ») — recommandé par la règle dom-6."""
    text = " · ".join(str(p) for p in parts if p)
    return {"status": "generated", "div": f'<div xmlns="http://www.w3.org/1999/xhtml">{escape(text)}</div>'}


def _clean(data):
    """Retire les clés vides : FHIR interdit les éléments vides ({}, [], "")."""
    if isinstance(data, dict):
        cleaned = {k: _clean(v) for k, v in data.items()}
        return {k: v for k, v in cleaned.items() if v not in (None, "", [], {})}
    if isinstance(data, list):
        cleaned = [_clean(v) for v in data]
        return [v for v in cleaned if v not in (None, "", [], {})]
    return data


# ---------------------------------------------------------------------------
# Ressources
# ---------------------------------------------------------------------------

def patient_to_fhir(patient):
    identifiers = [{"use": "official", "system": SYSTEM_PATIENT, "value": str(patient.uuid)}]
    if patient.cnib:
        identifiers.append({"system": SYSTEM_CNIB, "value": patient.cnib})

    contact = []
    if patient.contact_urgence_nom or patient.contact_urgence_tel:
        contact.append({
            "relationship": [{
                "coding": [{"system": V2_CONTACT_ROLE, "code": "C", "display": "Emergency Contact"}],
                "text": "Contact d'urgence",
            }],
            "name": {"text": patient.contact_urgence_nom},
            "telecom": [{"system": "phone", "value": patient.contact_urgence_tel}],
        })

    return _clean({
        "resourceType": "Patient",
        "id": fhir_id(patient),
        "meta": {"lastUpdated": _dt(patient.updated_at)},
        "text": _narrative(f"{patient.nom} {patient.prenom}", GENDER.get(patient.sexe), f"né(e) le {patient.date_naissance:%d/%m/%Y}"),
        "identifier": identifiers,
        "active": True,
        "name": [{"use": "official", "family": patient.nom, "given": [patient.prenom]}],
        "gender": GENDER.get(patient.sexe, "unknown"),
        "birthDate": patient.date_naissance.isoformat(),
        "telecom": [{"system": "phone", "value": patient.telephone, "use": "mobile"}],
        "address": [{"text": patient.adresse, "country": "BF"}] if patient.adresse else [],
        "contact": contact,
    })


def organization_to_fhir(org):
    return _clean({
        "resourceType": "Organization",
        "id": fhir_id(org),
        "text": _narrative(org.name, org.get_type_display(), org.city),
        "identifier": [{"system": f"{SYSTEM_PREFIX}:organization", "value": str(org.uuid)}],
        "active": org.is_active,
        "type": [{"text": org.get_type_display()}],
        "name": org.name,
        "address": [{"city": org.city, "district": org.region, "country": "BF"}],
    })


def encounter_to_fhir(encounter, ref):
    practitioner = encounter.practitioner
    data = {
        "resourceType": "Encounter",
        "id": fhir_id(encounter),
        "text": _narrative("Consultation", f"{encounter.date:%d/%m/%Y}", encounter.reason),
        "identifier": [{"system": f"{SYSTEM_PREFIX}:encounter", "value": str(encounter.uuid)}],
        "status": ENCOUNTER_STATUS.get(encounter.status, "unknown"),
        "class": {"system": V3_ACT_CODE, "code": "AMB", "display": "ambulatory"},
        "subject": {"reference": ref("Patient", fhir_id(encounter.patient))},
        "period": {"start": _dt(encounter.date)},
        "reasonCode": [{"text": encounter.reason}] if encounter.reason else [],
    }
    if practitioner:
        data["participant"] = [{
            "individual": {"display": practitioner.get_full_name() or practitioner.username},
        }]
    if encounter.organization_id:
        data["serviceProvider"] = {"reference": ref("Organization", fhir_id(encounter.organization))}
    return _clean(data)


def condition_to_fhir(condition, ref):
    code = {"text": condition.label}
    if condition.code:
        code["coding"] = [{"system": ICD10, "code": condition.code, "display": condition.label}]
    encounter = condition.encounter
    return _clean({
        "resourceType": "Condition",
        "id": fhir_id(condition),
        "text": _narrative("Diagnostic", condition.label, condition.code),
        "identifier": [{"system": f"{SYSTEM_PREFIX}:condition", "value": str(condition.pk)}],
        "clinicalStatus": {"coding": [{
            "system": CONDITION_CLINICAL,
            "code": CONDITION_STATUS.get(condition.status, "active"),
        }]},
        "code": code,
        "subject": {"reference": ref("Patient", fhir_id(encounter.patient))},
        "encounter": {"reference": ref("Encounter", fhir_id(encounter))},
        "recordedDate": _dt(condition.recorded_at),
    })


def medication_request_to_fhir(prescription, ref):
    encounter = prescription.encounter
    dosage_text = " — ".join(p for p in (prescription.dosage, prescription.duration) if p)
    return _clean({
        "resourceType": "MedicationRequest",
        "id": fhir_id(prescription),
        "text": _narrative("Prescription", prescription.medication, dosage_text),
        "identifier": [{"system": f"{SYSTEM_PREFIX}:medication-request", "value": str(prescription.pk)}],
        "status": "active",
        "intent": "order",
        "medicationCodeableConcept": {"text": prescription.medication},
        "subject": {"reference": ref("Patient", fhir_id(encounter.patient))},
        "encounter": {"reference": ref("Encounter", fhir_id(encounter))},
        "authoredOn": _dt(prescription.prescribed_at),
        "dosageInstruction": [{"text": dosage_text}] if dosage_text else [],
    })


def allergy_to_fhir(allergy, ref):
    data = {
        "resourceType": "AllergyIntolerance",
        "id": fhir_id(allergy),
        "text": _narrative("Allergie", allergy.substance, allergy.get_severity_display(), allergy.reaction),
        "identifier": [{"system": f"{SYSTEM_PREFIX}:allergy", "value": str(allergy.pk)}],
        "clinicalStatus": {"coding": [{"system": ALLERGY_CLINICAL, "code": "active"}]},
        "criticality": ALLERGY_CRITICALITY.get(allergy.severity),
        "code": {"text": allergy.substance},
        "patient": {"reference": ref("Patient", fhir_id(allergy.patient))},
        "recordedDate": _dt(allergy.recorded_at),
    }
    if allergy.reaction:
        data["reaction"] = [{
            "manifestation": [{"text": allergy.reaction}],
            "severity": ALLERGY_REACTION_SEVERITY.get(allergy.severity),
        }]
    return _clean(data)


def _observation(resource_id, patient_id, code_key, value, unit, effective, ref, identifier):
    loinc = OBSERVATION_CODES.get(code_key)
    if loinc:
        code = {"coding": [{"system": LOINC, "code": loinc[0], "display": loinc[1]}], "text": code_key}
        category = loinc[2]
    else:
        code, category = {"text": code_key}, None

    data = {
        "resourceType": "Observation",
        "id": resource_id,
        "text": _narrative(loinc[1] if loinc else code_key, f"{value} {unit}".strip()),
        "identifier": [identifier],
        "status": "final",
        "category": [{"coding": [{"system": OBS_CATEGORY, "code": category}]}] if category else [],
        "code": code,
        "subject": {"reference": ref("Patient", patient_id)},
        "effectiveDateTime": _dt(effective),
    }
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        number = None
    if number is not None and unit:
        data["valueQuantity"] = {"value": number, "unit": unit}
    else:
        data["valueString"] = f"{value} {unit}".strip()
    return _clean(data)


def observation_to_fhir(observation, ref):
    return _observation(
        fhir_id(observation),
        fhir_id(observation.patient),
        observation.code,
        observation.value,
        observation.unit,
        observation.observed_at,
        ref,
        {"system": f"{SYSTEM_PREFIX}:observation", "value": str(observation.pk)},
    )


def emergency_card_observations(card, ref, already_coded=()):
    """Groupe sanguin et rhésus saisis sur la carte d'urgence, en Observations FHIR.

    Ignorés si une Observation du même code existe déjà (pas de doublon).
    """
    resources = []
    for code_key, value in (("blood_group", card.blood_group), ("rhesus", card.rhesus)):
        if value and code_key not in already_coded:
            label = f"patients.emergencycard.{code_key}"
            resources.append(_observation(
                fhir_id(card, label),
                fhir_id(card.patient),
                code_key,
                value,
                "",
                card.updated_at,
                ref,
                {"system": f"{SYSTEM_PREFIX}:emergency-card", "value": f"{card.pk}:{code_key}"},
            ))
    return resources


def immunization_to_fhir(immunization, ref):
    return _clean({
        "resourceType": "Immunization",
        "id": fhir_id(immunization),
        "text": _narrative("Vaccination", immunization.vaccine, f"{immunization.date:%d/%m/%Y}", immunization.dose and f"dose {immunization.dose}"),
        "identifier": [{"system": f"{SYSTEM_PREFIX}:immunization", "value": str(immunization.pk)}],
        "status": "completed",
        "vaccineCode": {"text": immunization.vaccine},
        "patient": {"reference": ref("Patient", fhir_id(immunization.patient))},
        "occurrenceDateTime": immunization.date.isoformat(),
        "protocolApplied": [{"doseNumberString": immunization.dose}] if immunization.dose else [],
    })


# ---------------------------------------------------------------------------
# Dossier complet
# ---------------------------------------------------------------------------

def patient_record_resources(patient, ref=relative_ref):
    """Toutes les ressources FHIR du dossier d'un patient (Patient en premier)."""
    from patients.models import EmergencyCard

    encounters = list(
        patient.encounters.select_related("practitioner", "organization")
        .prefetch_related("conditions", "prescriptions")
        .order_by("date")
    )
    organizations = {e.organization_id: e.organization for e in encounters if e.organization_id}
    observations = list(patient.observations.all().order_by("observed_at"))

    resources = [patient_to_fhir(patient)]
    resources += [organization_to_fhir(org) for org in organizations.values()]
    for encounter in encounters:
        resources.append(encounter_to_fhir(encounter, ref))
        resources += [condition_to_fhir(c, ref) for c in encounter.conditions.all()]
        resources += [medication_request_to_fhir(m, ref) for m in encounter.prescriptions.all()]
    resources += [allergy_to_fhir(a, ref) for a in patient.allergies.all()]
    resources += [observation_to_fhir(o, ref) for o in observations]
    card = EmergencyCard.objects.filter(patient=patient).first()
    if card:
        resources += emergency_card_observations(card, ref, {o.code for o in observations})
    resources += [immunization_to_fhir(i, ref) for i in patient.immunizations.all().order_by("date")]
    return resources


def searchset_bundle(resources, full_url):
    """Bundle `searchset` (réponse de l'opération Patient/$everything)."""
    return {
        "resourceType": "Bundle",
        "type": "searchset",
        "total": len(resources),
        "entry": [
            {"fullUrl": full_url(r["resourceType"], r["id"]), "resource": r, "search": {"mode": "match"}}
            for r in resources
        ],
    }


def transaction_bundle(patient):
    """Bundle `transaction` idempotent, prêt à être envoyé à un serveur FHIR.

    Chaque ressource est écrite par « mise à jour conditionnelle » sur son
    identifiant MOCARTE : renvoyer le même dossier met à jour les ressources
    au lieu de les dupliquer. Les références internes utilisent des URN
    (urn:uuid:...) que le serveur remplace par ses propres identifiants.
    """

    def urn_ref(_resource_type, resource_id):
        return f"urn:uuid:{resource_id}"

    entries = []
    for resource in patient_record_resources(patient, ref=urn_ref):
        identifier = resource["identifier"][0]
        resource_id = resource.pop("id")
        resource.pop("meta", None)
        entries.append({
            "fullUrl": f"urn:uuid:{resource_id}",
            "resource": resource,
            "request": {
                "method": "PUT",
                "url": f"{resource['resourceType']}?identifier={identifier['system']}|{identifier['value']}",
            },
        })
    return {"resourceType": "Bundle", "type": "transaction", "entry": entries}
