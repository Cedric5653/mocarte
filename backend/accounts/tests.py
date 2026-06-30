import datetime

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Role, User
from audit.models import AuditLog
from encounters.models import Encounter, MedicationRequest
from organizations.models import OrgType, Organization
from patients.models import AllergyIntolerance, EmergencyCard, Patient, PatientCard


class HealthTest(APITestCase):
    """L'endpoint /api/health est public et renvoie {"status": "ok"}."""

    def test_health_public(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"status": "ok"})


class AuthTest(APITestCase):
    """Login via /api/auth/login renvoie un token JWT."""

    def setUp(self):
        self.soignant = User.objects.create_user(
            username="soignant_test",
            password="motdepasse123",
            role=Role.PRACTITIONER,
        )

    def test_login_retourne_token_jwt(self):
        response = self.client.post(
            "/api/auth/login",
            {"username": "soignant_test", "password": "motdepasse123"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_login_mauvais_mot_de_passe_renvoie_401(self):
        response = self.client.post(
            "/api/auth/login",
            {"username": "soignant_test", "password": "mauvais"},
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class PatientTest(APITestCase):
    """Un soignant peut lister et créer des patients ; un rôle non clinique reçoit 403."""

    def setUp(self):
        self.org = Organization.objects.create(name="CSPS Test", type=OrgType.CSPS)
        self.soignant = User.objects.create_user(
            username="soignant_t",
            password="motdepasse123",
            role=Role.PRACTITIONER,
            organization=self.org,
        )
        self.non_clinique = User.objects.create_user(
            username="patient_t",
            password="motdepasse123",
            role=Role.PATIENT,
        )
        token_resp = self.client.post(
            "/api/auth/login",
            {"username": "soignant_t", "password": "motdepasse123"},
        )
        self.token = token_resp.data["access"]

    def _auth(self, token=None):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token or self.token}")

    def test_soignant_peut_lister_patients(self):
        self._auth()
        response = self.client.get("/api/patients/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_soignant_peut_creer_patient(self):
        self._auth()
        payload = {
            "nom": "Compaoré",
            "prenom": "Fatou",
            "sexe": "F",
            "date_naissance": "1992-06-10",
            "telephone": "+22670000010",
        }
        response = self.client.post("/api/patients/", payload)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["nom"], "Compaoré")

    def test_role_non_clinique_recoit_403_sur_patients(self):
        token_nc = self.client.post(
            "/api/auth/login",
            {"username": "patient_t", "password": "motdepasse123"},
        ).data["access"]
        self._auth(token_nc)
        response = self.client.get("/api/patients/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class ResolveCardTest(APITestCase):
    """/api/resolve/<card_uuid> renvoie le bon patient pour un soignant authentifié."""

    def setUp(self):
        self.soignant = User.objects.create_user(
            username="soignant_r",
            password="motdepasse123",
            role=Role.PRACTITIONER,
        )
        self.patient = Patient.objects.create(
            nom="Zongo",
            prenom="Marie",
            sexe="F",
            date_naissance=datetime.date(1995, 5, 10),
        )
        self.card = PatientCard.objects.create(patient=self.patient)

        token_resp = self.client.post(
            "/api/auth/login",
            {"username": "soignant_r", "password": "motdepasse123"},
        )
        self.token = token_resp.data["access"]

    def test_resolve_card_retourne_bon_patient(self):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.token}")
        response = self.client.get(f"/api/resolve/{self.card.card_uuid}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["nom"], "Zongo")
        self.assertEqual(response.data["prenom"], "Marie")

    def test_resolve_card_inactive_retourne_404(self):
        self.card.active = False
        self.card.save()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.token}")
        response = self.client.get(f"/api/resolve/{self.card.card_uuid}")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class DeduplicationTest(APITestCase):
    """Déduplication à l'enregistrement des patients."""

    def setUp(self):
        self.soignant = User.objects.create_user(
            username="dup_soignant",
            password="motdepasse123",
            role=Role.PRACTITIONER,
        )
        token = self.client.post(
            "/api/auth/login",
            {"username": "dup_soignant", "password": "motdepasse123"},
        ).data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        # Patient existant — servira de doublon de référence
        Patient.objects.create(
            nom="Kabore",
            prenom="Awa",
            sexe="F",
            date_naissance=datetime.date(1988, 4, 12),
            telephone="+22670000050",
        )

    def test_doublon_nom_prenom_date_retourne_409(self):
        response = self.client.post(
            "/api/patients/",
            {
                "nom": "Kabore",
                "prenom": "Awa",
                "sexe": "F",
                "date_naissance": "1988-04-12",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("doublons", response.data)
        self.assertEqual(len(response.data["doublons"]), 1)
        self.assertEqual(response.data["doublons"][0]["nom"], "Kabore")

    def test_doublon_telephone_retourne_409(self):
        """Même téléphone suffit à déclencher le 409."""
        response = self.client.post(
            "/api/patients/",
            {
                "nom": "Autre",
                "prenom": "Personne",
                "sexe": "M",
                "date_naissance": "2000-01-01",
                "telephone": "+22670000050",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_doublon_force_cree_quand_meme(self):
        response = self.client.post(
            "/api/patients/",
            {
                "nom": "Kabore",
                "prenom": "Awa",
                "sexe": "F",
                "date_naissance": "1988-04-12",
                "force": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["nom"], "Kabore")

    def test_check_duplicates_retourne_candidats(self):
        response = self.client.get(
            "/api/patients/check_duplicates/",
            {"nom": "Kabore", "prenom": "Awa", "date_naissance": "1988-04-12"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["nom"], "Kabore")
        self.assertEqual(response.data[0]["prenom"], "Awa")

    def test_check_duplicates_sans_parametre_retourne_liste_vide(self):
        response = self.client.get("/api/patients/check_duplicates/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])

    def test_patient_unique_cree_sans_409(self):
        response = self.client.post(
            "/api/patients/",
            {
                "nom": "Sawadogo",
                "prenom": "Bertrand",
                "sexe": "M",
                "date_naissance": "1975-11-03",
                "telephone": "+22670000099",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)


class QRImageTest(APITestCase):
    """GET /api/cards/<card_uuid>/image renvoie un PNG valide."""

    def setUp(self):
        self.soignant = User.objects.create_user(
            username="qr_soignant",
            password="motdepasse123",
            role=Role.PRACTITIONER,
        )
        token = self.client.post(
            "/api/auth/login",
            {"username": "qr_soignant", "password": "motdepasse123"},
        ).data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        patient = Patient.objects.create(
            nom="Test",
            prenom="QR",
            sexe="M",
            date_naissance=datetime.date(2000, 1, 1),
        )
        self.card = PatientCard.objects.create(patient=patient)

    def test_image_retourne_200_png(self):
        response = self.client.get(f"/api/cards/{self.card.card_uuid}/image")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "image/png")
        # Vérifier la signature PNG (magic bytes)
        self.assertEqual(response.content[:4], b"\x89PNG")

    def test_image_carte_inactive_retourne_404(self):
        self.card.active = False
        self.card.save()
        response = self.client.get(f"/api/cards/{self.card.card_uuid}/image")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_image_sans_auth_retourne_401(self):
        self.client.credentials()  # supprime le token
        response = self.client.get(f"/api/cards/{self.card.card_uuid}/image")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_issue_card_retourne_url_image(self):
        """L'action issue_card renvoie le champ qr_image_url."""
        patient = Patient.objects.create(
            nom="Issuer",
            prenom="Test",
            sexe="F",
            date_naissance=datetime.date(1990, 3, 20),
        )
        response = self.client.post(f"/api/patients/{patient.pk}/issue_card/")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("qr_image_url", response.data)
        self.assertIn("/api/cards/", response.data["qr_image_url"])
        self.assertIn("/image", response.data["qr_image_url"])


class EmergencyCardTest(APITestCase):
    """Carte d'urgence : assemblage, mise à jour et accès d'urgence par scan."""

    def setUp(self):
        self.org = Organization.objects.create(name="CSPS Urgence", type=OrgType.CSPS)
        self.soignant = User.objects.create_user(
            username="ec_soignant",
            password="motdepasse123",
            role=Role.PRACTITIONER,
            organization=self.org,
        )
        token = self.client.post(
            "/api/auth/login",
            {"username": "ec_soignant", "password": "motdepasse123"},
        ).data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        self.patient = Patient.objects.create(
            nom="Diallo",
            prenom="Fatoumata",
            sexe="F",
            date_naissance=datetime.date(1990, 6, 15),
            donneur_organes=True,
            contact_urgence_nom="Mamadou Diallo",
            contact_urgence_tel="+22670000030",
        )
        EmergencyCard.objects.create(
            patient=self.patient,
            blood_group="A",
            rhesus="+",
            notes="Diabétique type 2",
        )
        AllergyIntolerance.objects.create(
            patient=self.patient,
            substance="Aspirine",
            severity=AllergyIntolerance.Severity.MODERATE,
            reaction="Urticaire",
        )
        encounter = Encounter.objects.create(
            patient=self.patient,
            practitioner=self.soignant,
            organization=self.org,
            date=timezone.now(),
            reason="Contrôle diabète",
            status=Encounter.Status.FINISHED,
        )
        MedicationRequest.objects.create(
            encounter=encounter,
            medication="Metformine 500mg",
            dosage="1 comprimé/jour",
            duration="30 jours",
        )
        self.card = PatientCard.objects.create(patient=self.patient)

    # --- GET ---

    def test_emergency_card_agrege_groupe_sanguin(self):
        response = self.client.get(f"/api/patients/{self.patient.pk}/emergency_card/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["blood_group"], "A")
        self.assertEqual(response.data["rhesus"], "+")

    def test_emergency_card_agrege_allergies(self):
        response = self.client.get(f"/api/patients/{self.patient.pk}/emergency_card/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["allergies"]), 1)
        self.assertEqual(response.data["allergies"][0]["substance"], "Aspirine")

    def test_emergency_card_agrege_traitements_en_cours(self):
        response = self.client.get(f"/api/patients/{self.patient.pk}/emergency_card/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("Metformine 500mg", response.data["traitements_en_cours"])

    def test_emergency_card_inclut_donneur_et_contact(self):
        response = self.client.get(f"/api/patients/{self.patient.pk}/emergency_card/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["donneur_organes"])
        self.assertEqual(response.data["contact_urgence_nom"], "Mamadou Diallo")
        self.assertEqual(response.data["contact_urgence_tel"], "+22670000030")

    # --- PATCH ---

    def test_patch_modifie_groupe_sanguin_et_rhesus(self):
        response = self.client.patch(
            f"/api/patients/{self.patient.pk}/emergency_card/",
            {"blood_group": "B", "rhesus": "-"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["blood_group"], "B")
        self.assertEqual(response.data["rhesus"], "-")
        # Vérifier la persistance en base
        card = EmergencyCard.objects.get(patient=self.patient)
        self.assertEqual(card.blood_group, "B")
        self.assertEqual(card.rhesus, "-")

    def test_patch_modifie_donneur_organes(self):
        response = self.client.patch(
            f"/api/patients/{self.patient.pk}/emergency_card/",
            {"donneur_organes": False},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["donneur_organes"])
        self.patient.refresh_from_db()
        self.assertFalse(self.patient.donneur_organes)

    def test_patch_modifie_contact_urgence(self):
        response = self.client.patch(
            f"/api/patients/{self.patient.pk}/emergency_card/",
            {"contact_urgence_nom": "Awa Diallo", "contact_urgence_tel": "+22670000031"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["contact_urgence_nom"], "Awa Diallo")
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.contact_urgence_nom, "Awa Diallo")

    # --- Accès d'urgence par scan ---

    def test_resolve_emergency_retourne_carte_urgence(self):
        response = self.client.get(f"/api/resolve/{self.card.card_uuid}/emergency")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("blood_group", response.data)
        self.assertIn("allergies", response.data)
        self.assertIn("traitements_en_cours", response.data)
        self.assertIn("donneur_organes", response.data)

    def test_resolve_emergency_ne_contient_pas_historique(self):
        response = self.client.get(f"/api/resolve/{self.card.card_uuid}/emergency")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Ne doit PAS contenir l'historique complet des consultations
        self.assertNotIn("encounters", response.data)
        self.assertNotIn("last_encounters", response.data)
        self.assertNotIn("documents", response.data)
        self.assertNotIn("immunizations", response.data)

    def test_resolve_emergency_journalise_emergency_access(self):
        AuditLog.objects.all().delete()  # isoler ce test
        self.client.get(f"/api/resolve/{self.card.card_uuid}/emergency")
        log = AuditLog.objects.filter(action="EMERGENCY_ACCESS").first()
        self.assertIsNotNone(log)
        self.assertEqual(log.resource_type, "EmergencyCard")
