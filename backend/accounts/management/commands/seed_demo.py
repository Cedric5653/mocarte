import datetime

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import Role, User
from encounters.models import Condition, Encounter, MedicationRequest
from organizations.models import OrgType, Organization
from patients.models import (
    AllergyIntolerance,
    EmergencyCard,
    Patient,
    PatientCard,
)

ADMIN_PASSWORD = "Admin1234!"
SOIGNANT_PASSWORD = "Soignant1234!"


class Command(BaseCommand):
    help = "Insère des données de démonstration (idempotent — relançable sans doublon)."

    def handle(self, *args, **options):
        # 1. Structure
        org, _ = Organization.objects.get_or_create(
            name="CSPS Exemple",
            defaults={
                "type": OrgType.CSPS,
                "city": "Ouagadougou",
                "region": "Centre",
            },
        )
        self.stdout.write(f"  Structure    : {org}")

        # 2. Compte admin
        admin, created = User.objects.get_or_create(
            username="admin_demo",
            defaults={
                "role": Role.ADMIN,
                "first_name": "Admin",
                "last_name": "MOCARTE",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            admin.set_password(ADMIN_PASSWORD)
            admin.save()

        # 3. Compte soignant
        soignant, created = User.objects.get_or_create(
            username="soignant_demo",
            defaults={
                "role": Role.PRACTITIONER,
                "first_name": "Boubacar",
                "last_name": "SAWADOGO",
                "organization": org,
                "profession": "Médecin généraliste",
            },
        )
        if created:
            soignant.set_password(SOIGNANT_PASSWORD)
            soignant.save()

        # 4. Patients
        patient1, _ = Patient.objects.get_or_create(
            nom="Kaboré",
            prenom="Aminata",
            date_naissance=datetime.date(1985, 3, 15),
            defaults={
                "sexe": "F",
                "telephone": "+22670000001",
                "contact_urgence_nom": "Oumarou Kaboré",
                "contact_urgence_tel": "+22670000099",
                "donneur_organes": False,
                "created_by": soignant,
            },
        )
        # Enrichir le contact d'urgence si relance sur données existantes
        Patient.objects.filter(pk=patient1.pk, contact_urgence_nom="").update(
            contact_urgence_nom="Oumarou Kaboré",
            contact_urgence_tel="+22670000099",
        )
        patient1.refresh_from_db()

        patient2, _ = Patient.objects.get_or_create(
            nom="Ouédraogo",
            prenom="Ibrahim",
            date_naissance=datetime.date(1990, 7, 22),
            defaults={
                "sexe": "M",
                "telephone": "+22670000002",
                "created_by": soignant,
            },
        )

        # 5. Carte d'urgence (groupe sanguin O+)
        EmergencyCard.objects.get_or_create(
            patient=patient1,
            defaults={
                "blood_group": "O",
                "rhesus": "+",
                "notes": "Allergie Pénicilline (choc anaphylactique). Traitement paludisme en cours.",
            },
        )

        # 6. Allergie Pénicilline
        AllergyIntolerance.objects.get_or_create(
            patient=patient1,
            substance="Pénicilline",
            defaults={
                "severity": AllergyIntolerance.Severity.HIGH,
                "reaction": "Choc anaphylactique",
            },
        )

        # 7. Consultation + diagnostic + prescription
        encounter, enc_created = Encounter.objects.get_or_create(
            patient=patient1,
            practitioner=soignant,
            defaults={
                "organization": org,
                "date": timezone.now(),
                "reason": "Fièvre et céphalées",
                "status": Encounter.Status.FINISHED,
            },
        )

        if enc_created:
            Condition.objects.create(
                encounter=encounter,
                label="Paludisme simple",
                code="B54",
                status=Condition.Status.ACTIVE,
            )
            MedicationRequest.objects.create(
                encounter=encounter,
                medication="Artéméther-Luméfantrine",
                dosage="4 comprimés 2×/jour pendant 3 jours",
                duration="3 jours",
            )

        # 8. Carte QR (une seule carte active)
        if not patient1.cards.filter(active=True).exists():
            PatientCard.objects.create(patient=patient1)

        card = patient1.cards.filter(active=True).first()

        self.stdout.write(self.style.SUCCESS("\n=== Données de démonstration insérées ==="))
        self.stdout.write(f"  Admin        : admin_demo     / {ADMIN_PASSWORD}")
        self.stdout.write(f"  Soignant     : soignant_demo  / {SOIGNANT_PASSWORD}")
        self.stdout.write(f"  Patient 1    : {patient1}")
        self.stdout.write(f"  Patient 2    : {patient2}")
        if card:
            self.stdout.write(f"  Carte QR     : {card.card_uuid}")
        self.stdout.write(
            "\nLancer : python manage.py runserver  ->  http://localhost:8000/api/"
        )
