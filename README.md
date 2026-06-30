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
│   ├── requirements.txt
│   └── Dockerfile
├── web/                    # App soignant (Vue 3) — à initialiser
├── mobile/                 # App patient (React Native) — à initialiser
├── docs/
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
pip install -r requirements.txt
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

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

## Plan de travail (incréments)

- [x] **Sprint 0 — Socle** : modèle de données FHIR, authentification + rôles, journal d'accès *(ce squelette)*
- [ ] **Sprint 1 — Patient & carte QR** : enregistrement, déduplication, émission/scan de carte
- [ ] **Sprint 2 — Carte d'urgence** : saisie + accès rapide par scan
- [ ] **Sprint 3 — Consultation** : diagnostics, prescriptions, vaccinations
- [ ] **Sprint 4 — IA** : OCR avec validation, résumé automatique, alertes
- [ ] **Sprint 5 — Mobile & hors ligne** : app React Native + synchronisation
- [ ] **Sprint 6 — Durcissement & pilote** : chiffrement, sauvegardes, déploiement

## Rôles

`ADMIN`, `STRUCTURE_ADMIN`, `PRACTITIONER`, `MIDWIFE_NURSE`, `LAB`, `AUTHORITY`, `PATIENT`.
Accès clinique réservé au personnel soignant ; les autorités n'accèdent qu'à des données agrégées (à implémenter).
> TODO : faire respecter le **consentement** du patient pour le partage inter-structures.
