"""Envoie le dossier d'un patient vers un serveur FHIR R4 (HAPI FHIR, OpenMRS FHIR2…).

Exemples :
    # Afficher le Bundle transaction sans rien envoyer
    python manage.py fhir_push <uuid-patient>

    # Faire valider le Bundle par le serveur (rien n'est enregistré)
    python manage.py fhir_push <uuid-patient> --validate

    # Envoyer réellement le dossier
    python manage.py fhir_push <uuid-patient> --send

ATTENTION : le serveur par défaut (hapi.fhir.org) est PUBLIC. N'y envoyez
que des données fictives. Pour de vraies données, utilisez un serveur
hébergé sous contrôle (variable FHIR_SERVER_URL ou option --server).
"""

import json
import urllib.error
import urllib.request

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from audit.models import AuditLog
from fhir_api.mappers import transaction_bundle
from patients.models import Patient

FHIR_JSON = "application/fhir+json"


def post_json(url, payload, timeout=60):
    """POST JSON FHIR ; renvoie (code HTTP, corps décodé)."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": FHIR_JSON, "Accept": FHIR_JSON},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        try:
            return error.code, json.loads(body)
        except ValueError:
            return error.code, {"raw": body}
    except urllib.error.URLError as error:
        raise CommandError(f"Serveur FHIR injoignable : {error.reason}") from error


def summarize_outcome(outcome):
    """Lignes lisibles d'un OperationOutcome."""
    return [
        f"[{issue.get('severity')}] {issue.get('diagnostics') or issue.get('details', {}).get('text', '')}"
        for issue in outcome.get("issue", [])
    ]


class Command(BaseCommand):
    help = "Exporte le dossier d'un patient en Bundle FHIR transaction et l'envoie à un serveur FHIR R4."

    def add_arguments(self, parser):
        parser.add_argument("patient_uuid", help="UUID MOCARTE du patient")
        parser.add_argument("--server", default=None, help="URL de base du serveur FHIR R4")
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--validate", action="store_true", help="Faire valider le Bundle ($validate), sans l'enregistrer")
        mode.add_argument("--send", action="store_true", help="Envoyer réellement le Bundle (transaction)")

    def handle(self, *args, **options):
        patient = Patient.objects.filter(uuid=options["patient_uuid"]).first()
        if patient is None:
            raise CommandError(f"Patient {options['patient_uuid']} introuvable")

        bundle = transaction_bundle(patient)
        server = (options["server"] or settings.FHIR_SERVER_URL).rstrip("/")

        if not (options["validate"] or options["send"]):
            self.stdout.write(json.dumps(bundle, ensure_ascii=False, indent=2))
            self.stderr.write(f"{len(bundle['entry'])} ressources. Rien n'a été envoyé (ajoutez --validate ou --send).")
            return

        if "hapi.fhir.org" in server:
            self.stderr.write(self.style.WARNING(
                "Serveur PUBLIC : n'y envoyez que des données fictives."
            ))

        if options["validate"]:
            code, outcome = post_json(f"{server}/Bundle/$validate", bundle)
            lines = summarize_outcome(outcome)
            errors = [line for line in lines if line.startswith(("[error]", "[fatal]"))]
            for line in lines:
                self.stdout.write(line)
            if code >= 400 or errors:
                raise CommandError(f"Validation refusée (HTTP {code}, {len(errors)} erreur(s)).")
            self.stdout.write(self.style.SUCCESS(f"Bundle valide pour {server} (HTTP {code})."))
            return

        code, response = post_json(server, bundle)
        if code >= 400 or response.get("resourceType") != "Bundle":
            for line in summarize_outcome(response):
                self.stderr.write(line)
            raise CommandError(f"Envoi refusé par le serveur (HTTP {code}).")

        AuditLog.log(None, "FHIR_PUSH", "Patient", patient.uuid)
        for entry in response.get("entry", []):
            answer = entry.get("response", {})
            self.stdout.write(f"{answer.get('status', '?'):<12} {server}/{answer.get('location', '')}")
        self.stdout.write(self.style.SUCCESS(
            f"{len(response.get('entry', []))} ressources enregistrées sur {server}."
        ))
