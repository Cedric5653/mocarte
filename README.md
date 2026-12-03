# MOCARTE — Carnet de santé numérique (Projet LAFI LA VIIM)

Plateforme de dossier patient unique, accessible entre structures de santé, avec identification
par carte à QR code et assistance par IA (OCR, résumé, alertes). MVP construit sur mesure,
**modèle de données aligné FHIR**, OpenMRS / ENDOS-BF comme architecture cible à l'échelle.

## Architecture du dépôt

```
mocarte/
├── backend/                # API REST (Django + DRF) — source de vérité
│   ├── config/             # Projet Django (settings, urls, celery)
│   ├── accounts/           # Utilisateurs, rôles, authentification (FHIR Practitioner)
│   ├── organizations/      # Structures de santé (FHIR Organization)
│   ├── patients/           # Patient, carte d'urgence, allergies, vaccinations, documents, carte QR
│   ├── encounters/         # Consultations, diagnostics, prescriptions (FHIR Encounter/Condition/MedicationRequest)
│   ├── audit/              # Journal d'accès (FHIR AuditEvent)
│   ├── ocr/                # Tâches OCR (Celery) — numérisation des carnets papier
│   ├── fhir_api/           # Interopérabilité HL7 FHIR R4 (API de lecture + export vers HAPI FHIR)
│   ├── requirements.txt
│   ├── requirements-dev.txt  # dépendances de test (validateur FHIR)
│   └── Dockerfile
├── web/                    # App soignant (Vue 3) — à initialiser
├── mobile/                 # App patient (React Native) — à initialiser
├── docs/
├── .github/workflows/ci.yml  # Intégration continue : contrôles + tests à chaque push
└── docker-compose.yml      # PostgreSQL + Redis + API + worker Celery
```

## Démarrage rapide (Docker)

```bash
cp .env.example .env
docker compose up --build
# Dans un autre terminal : créer un compte admin
docker compose exec web python manage.py createsuperuser
```

API disponible sur `http://localhost:8000/api/`, admin Django sur `http://localhost:8000/admin/`.

### Sans Docker

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # ou requirements.txt sans les outils de test
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### Tests

```bash
cd backend
python manage.py test        # 43 tests : authentification, rôles, doublons, carte QR, carte d'urgence, FHIR
```

Les mêmes contrôles tournent automatiquement sur GitHub à chaque `push` et à chaque pull request
(`.github/workflows/ci.yml`) : configuration Django, migrations manquantes, puis tests sur PostgreSQL 16.

## Interopérabilité HL7 FHIR R4

Le dossier patient est exposé au format **FHIR R4**, le standard d'échange utilisé par HAPI FHIR,
OpenMRS et la plateforme OpenHIE.

| Méthode | Endpoint | Rôle |
|---|---|---|
| GET | `/api/fhir/metadata` | CapabilityStatement (public, sans donnée patient) |
| GET | `/api/fhir/Patient/{uuid}` | Ressource `Patient` |
| GET | `/api/fhir/Patient/{uuid}/$everything` | Dossier complet en `Bundle` : Patient, Organization, Encounter, Condition, MedicationRequest, AllergyIntolerance, Observation, Immunization |

- Réponses en `application/fhir+json` ; erreurs au format `OperationOutcome`.
- Accès réservé au personnel soignant (JWT) ; chaque lecture est journalisée (`FHIR_READ`, `FHIR_EXPORT`).
- Codages standard : **LOINC** (groupe sanguin 883-9, rhésus 10331-7, poids, taille, température,
  tension), **CIM-10** pour les diagnostics, **HL7 v2/v3** pour les rôles et classes de rencontre.
- Les identifiants MOCARTE utilisent l'espace `urn:mocarte:sid:*`, à remplacer par les URI
  officielles dès qu'elles seront définies au niveau national.

### Envoi vers un serveur FHIR (HAPI FHIR, OpenMRS FHIR2…)

```bash
python manage.py fhir_push <uuid-patient>              # affiche le Bundle transaction, n'envoie rien
python manage.py fhir_push <uuid-patient> --validate   # validation par le serveur ($validate), sans enregistrement
python manage.py fhir_push <uuid-patient> --send       # envoi réel
```

Le Bundle est **idempotent** : chaque ressource est écrite par mise à jour conditionnelle sur son
identifiant MOCARTE. Renvoyer un dossier met à jour les ressources existantes au lieu de les dupliquer.
Serveur cible : variable `FHIR_SERVER_URL` ou option `--server`.

> ⚠️ Le serveur par défaut (`hapi.fhir.org`) est **public** : n'y envoyer que des données fictives.

Vérification réalisée le 2 décembre 2026 sur `https://hapi.fhir.org/baseR4` avec un patient fictif :
validation sans erreur, 10 ressources créées puis mises à jour sans doublon au second envoi, et
références (Encounter → Patient, Condition → Encounter…) correctement résolues côté serveur.

## Modèle de données (aligné FHIR)

| Modèle | App | Ressource FHIR |
|---|---|---|
| `User` | accounts | Practitioner |
| `Organization` | organizations | Organization |
| `Patient` | patients | Patient |
| `EmergencyCard` | patients | Composition |
| `AllergyIntolerance` | patients | AllergyIntolerance |
| `Observation` | patients | Observation |
| `Immunization` | patients | Immunization |
| `DocumentReference` | patients | DocumentReference |
| `Consent` | patients | Consent |
| `PatientCard` | patients | (carte QR émise) |
| `Encounter` | encounters | Encounter |
| `Condition` | encounters | Condition |
| `MedicationRequest` | encounters | MedicationRequest |
| `AuditLog` | audit | AuditEvent |

## API — points d'entrée principaux

| Méthode | Endpoint | Rôle |
|---|---|---|
| POST | `/api/auth/login` | Authentification (JWT) |
| POST | `/api/auth/refresh` | Rafraîchir le token |
| GET | `/api/me` | Profil de l'utilisateur connecté |
| GET/POST | `/api/patients` | Rechercher / créer un patient |
| GET | `/api/patients/{id}` | Dossier patient |
| GET | `/api/patients/{id}/emergency_card` | Carte d'urgence |
| GET | `/api/patients/{id}/summary` | Résumé automatique de l'historique |
| POST | `/api/patients/{id}/issue_card` | Émettre une carte QR |
| GET | `/api/resolve/{card_uuid}` | Résoudre un scan QR → patient |
| GET/POST | `/api/encounters` | Consultations |
| GET/POST | `/api/conditions` | Diagnostics |
| GET/POST | `/api/prescriptions` | Prescriptions (renvoie les alertes) |
| GET/POST | `/api/documents` | Documents (déclenche l'OCR) |
| GET | `/api/audit-logs` | Journal d'accès (admin) |
| GET | `/api/fhir/...` | Interopérabilité FHIR R4 (voir ci-dessus) |

## Plan de travail (incréments)

- [x] **Sprint 0 — Socle** : modèle de données FHIR, authentification + rôles, journal d'accès, intégration continue
- [x] **Sprint 1 — Patient & carte QR** (API) : enregistrement, déduplication, émission/scan de carte, image QR
- [x] **Sprint 2 — Carte d'urgence** (API) : saisie + accès rapide par scan, journalisé
- [x] **Interopérabilité** : API FHIR R4 en lecture + export vers HAPI FHIR (Bundle transaction idempotent)
- [ ] **Sprint 3 — Consultation** : diagnostics, prescriptions, vaccinations
- [ ] **Sprint 4 — IA** : OCR avec validation, résumé automatique, alertes
- [ ] **Sprint 5 — Mobile & hors ligne** : app React Native + synchronisation
- [ ] **Sprint 6 — Durcissement & pilote** : chiffrement, sauvegardes, déploiement

## Rôles

`ADMIN`, `STRUCTURE_ADMIN`, `PRACTITIONER`, `MIDWIFE_NURSE`, `LAB`, `AUTHORITY`, `PATIENT`.
Accès clinique réservé au personnel soignant ; les autorités n'accèdent qu'à des données agrégées (à implémenter).
> TODO : faire respecter le **consentement** du patient pour le partage inter-structures.
