"""Tests de l'export FHIR R4.

La conformité est vérifiée avec `fhir.resources` (modèles FHIR R4B, très proches
de R4 pour les ressources utilisées) : une ressource mal formée lève une erreur.
"""

import datetime
import io
import json
from unittest import mock

from django.core.management import CommandError, call_command
from django.utils import timezone
from fhir.resources.R4B.bundle import Bundle
from fhir.resources.R4B.capabilitystatement import CapabilityStatement
from fhir.resources.R4B.patient import Patient as FhirPatient
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Role, User
from audit.models import AuditLog
from encounters.models import Condition, Encounter, MedicationRequest
from fhir_api.mappers import transaction_bundle
from organizations.models import OrgType, Organization
from patients.models import (
    AllergyIntolerance,
    EmergencyCard,
    Immunization,
    Observation,
    Patient,
)


def make_record():
    """Dossier fictif complet : patient, structure, consultation, etc."""
    org = Organization.objects.create(name="CSPS Démo", type=OrgType.CSPS, city="Ouagadougou", region="Centre")
    doctor = User.objects.create_user(
        username="dr_demo", password="motdepasse123", role=Role.PRACTITIONER,
        first_name="Awa", last_name="Démo", organization=org,
    )
    patient = Patient.objects.create(
        nom="DEMO", prenom="Patient", sexe="F", date_naissance=datetime.date(1990, 5, 17),
        cnib="B0000000", telephone="+22600000000", adresse="Secteur 15, Ouagadougou",
        contact_urgence_nom="Contact Démo", contact_urgence_tel="+22600000001",
    )
    encounter = Encounter.objects.create(
        patient=patient, practitioner=doctor, organization=org,
        date=timezone.now() - datetime.timedelta(days=3), reason="Fièvre", status=Encounter.Status.FINISHED,
    )
    Condition.objects.create(encounter=encounter, code="B54", label="Paludisme")
    MedicationRequest.objects.create(
        encounter=encounter, medication="Artéméther-luméfantrine", dosage="2 cp matin et soir", duration="3 jours",
    )
    AllergyIntolerance.objects.create(
        patient=patient, substance="Pénicilline", severity=AllergyIntolerance.Severity.HIGH, reaction="Urticaire",
    )
    Observation.objects.create(patient=patient, code="weight", value="62", unit="kg")
    EmergencyCard.objects.create(patient=patient, blood_group="O", rhesus="+")
    Immunization.objects.create(patient=patient, vaccine="Fièvre jaune", date=datetime.date(2020, 1, 10), dose="1")
    return patient, doctor


class FhirApiTest(APITestCase):
    def setUp(self):
        self.patient, self.doctor = make_record()
        self.client.force_authenticate(self.doctor)

    def test_metadata_public_et_valide(self):
        self.client.force_authenticate(None)
        response = self.client.get("/api/fhir/metadata")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        CapabilityStatement.model_validate(response.json())

    def test_patient_read_conforme_fhir(self):
        response = self.client.get(f"/api/fhir/Patient/{self.patient.uuid}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response["Content-Type"].startswith("application/fhir+json"))
        resource = FhirPatient.model_validate(response.json())
        self.assertEqual(resource.id, str(self.patient.uuid))
        self.assertEqual(resource.gender, "female")
        self.assertEqual(resource.name[0].family, "DEMO")
        self.assertEqual(str(resource.birthDate), "1990-05-17")
        systems = {i.system: i.value for i in resource.identifier}
        self.assertEqual(systems["urn:mocarte:sid:cnib"], "B0000000")
        self.assertEqual(resource.contact[0].relationship[0].coding[0].code, "C")

    def test_patient_read_journalise(self):
        self.client.get(f"/api/fhir/Patient/{self.patient.uuid}")
        self.assertTrue(
            AuditLog.objects.filter(action="FHIR_READ", resource_uuid=str(self.patient.uuid)).exists()
        )

    def test_patient_inconnu_renvoie_operation_outcome(self):
        response = self.client.get("/api/fhir/Patient/00000000-0000-0000-0000-000000000000")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.json()["resourceType"], "OperationOutcome")

    def test_sans_authentification_401(self):
        self.client.force_authenticate(None)
        response = self.client.get(f"/api/fhir/Patient/{self.patient.uuid}")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_role_non_clinique_403(self):
        self.client.force_authenticate(User.objects.create_user(username="autorite", password="x", role=Role.AUTHORITY))
        response = self.client.get(f"/api/fhir/Patient/{self.patient.uuid}/$everything")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_everything_bundle_valide_et_complet(self):
        response = self.client.get(f"/api/fhir/Patient/{self.patient.uuid}/$everything")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        Bundle.model_validate(data)  # lève une erreur si une ressource n'est pas conforme

        types = [e["resource"]["resourceType"] for e in data["entry"]]
        self.assertEqual(types[0], "Patient")
        for expected in ("Organization", "Encounter", "Condition", "MedicationRequest",
                         "AllergyIntolerance", "Observation", "Immunization"):
            self.assertIn(expected, types)
        self.assertEqual(data["total"], len(data["entry"]))
        self.assertTrue(AuditLog.objects.filter(action="FHIR_EXPORT").exists())

    def test_everything_toutes_les_references_se_resolvent(self):
        data = self.client.get(f"/api/fhir/Patient/{self.patient.uuid}/$everything").json()
        present = {f"{e['resource']['resourceType']}/{e['resource']['id']}" for e in data["entry"]}

        def references(node):
            if isinstance(node, dict):
                for key, value in node.items():
                    if key == "reference":
                        yield value
                    else:
                        yield from references(value)
            elif isinstance(node, list):
                for item in node:
                    yield from references(item)

        found = list(references(data))
        self.assertTrue(found)
        for ref in found:
            self.assertIn(ref, present)

    def test_codages_standard(self):
        data = self.client.get(f"/api/fhir/Patient/{self.patient.uuid}/$everything").json()
        resources = [e["resource"] for e in data["entry"]]

        condition = next(r for r in resources if r["resourceType"] == "Condition")
        self.assertEqual(condition["code"]["coding"][0]["system"], "http://hl7.org/fhir/sid/icd-10")
        self.assertEqual(condition["code"]["coding"][0]["code"], "B54")

        loinc = {
            r["code"]["coding"][0]["code"]: r
            for r in resources
            if r["resourceType"] == "Observation" and r["code"].get("coding")
        }
        self.assertEqual(loinc["883-9"]["valueString"], "O")        # groupe sanguin (carte d'urgence)
        self.assertEqual(loinc["10331-7"]["valueString"], "+")      # rhésus
        self.assertEqual(loinc["29463-7"]["valueQuantity"]["value"], 62.0)  # poids

        allergy = next(r for r in resources if r["resourceType"] == "AllergyIntolerance")
        self.assertEqual(allergy["criticality"], "high")
        self.assertEqual(allergy["reaction"][0]["severity"], "severe")

    def test_pas_de_doublon_groupe_sanguin(self):
        Observation.objects.create(patient=self.patient, code="blood_group", value="O")
        data = self.client.get(f"/api/fhir/Patient/{self.patient.uuid}/$everything").json()
        blood = [
            e for e in data["entry"]
            if e["resource"]["resourceType"] == "Observation"
            and e["resource"]["code"].get("coding", [{}])[0].get("code") == "883-9"
        ]
        self.assertEqual(len(blood), 1)


class FhirPushCommandTest(APITestCase):
    def setUp(self):
        self.patient, _ = make_record()

    def test_bundle_transaction_valide_et_idempotent(self):
        bundle = transaction_bundle(self.patient)
        Bundle.model_validate(bundle)
        self.assertEqual(bundle["type"], "transaction")
        for entry in bundle["entry"]:
            self.assertTrue(entry["fullUrl"].startswith("urn:uuid:"))
            self.assertEqual(entry["request"]["method"], "PUT")
            self.assertIn("?identifier=urn:mocarte:sid:", entry["request"]["url"])
        # Deux exports successifs produisent le même Bundle (aucun doublon côté serveur).
        self.assertEqual(json.dumps(bundle, sort_keys=True), json.dumps(transaction_bundle(self.patient), sort_keys=True))

    def test_sans_option_rien_n_est_envoye(self):
        with mock.patch("fhir_api.management.commands.fhir_push.post_json") as post:
            out = io.StringIO()
            call_command("fhir_push", str(self.patient.uuid), stdout=out, stderr=io.StringIO())
        post.assert_not_called()
        self.assertEqual(json.loads(out.getvalue())["type"], "transaction")

    def test_send_affiche_les_ressources_creees(self):
        reply = {
            "resourceType": "Bundle",
            "type": "transaction-response",
            "entry": [{"response": {"status": "201 Created", "location": "Patient/42/_history/1"}}],
        }
        with mock.patch("fhir_api.management.commands.fhir_push.post_json", return_value=(200, reply)) as post:
            out = io.StringIO()
            call_command("fhir_push", str(self.patient.uuid), "--send", "--server", "http://fhir.test/fhir",
                         stdout=out, stderr=io.StringIO())
        self.assertEqual(post.call_args.args[0], "http://fhir.test/fhir")
        self.assertIn("Patient/42/_history/1", out.getvalue())
        self.assertTrue(AuditLog.objects.filter(action="FHIR_PUSH").exists())

    def test_send_refuse_leve_une_erreur(self):
        outcome = {"resourceType": "OperationOutcome", "issue": [{"severity": "error", "diagnostics": "refusé"}]}
        with mock.patch("fhir_api.management.commands.fhir_push.post_json", return_value=(400, outcome)):
            with self.assertRaises(CommandError):
                call_command("fhir_push", str(self.patient.uuid), "--send", "--server", "http://fhir.test/fhir",
                             stdout=io.StringIO(), stderr=io.StringIO())

    def test_patient_inconnu(self):
        with self.assertRaises(CommandError):
            call_command("fhir_push", "00000000-0000-0000-0000-000000000000", stdout=io.StringIO())
