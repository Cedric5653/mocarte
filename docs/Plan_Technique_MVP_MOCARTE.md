# Plan technique de mise en œuvre — MVP MOCARTE
### Projet LAFI LA VIIM — Carnet de santé numérique

**Version :** 1.0 · Document de travail interne
**Public :** équipe technique (référent : NANA U. Cédric)
**Approche retenue :** application sur mesure dans la stack de l'équipe, modèle de données aligné sur le standard **FHIR**, avec OpenMRS / ENDOS-BF comme architecture cible à l'échelle.

---

## 1. Objectif et périmètre du MVP

L'objectif du MVP est de livrer, en environ six mois, une **première version pilotable** qui démontre la valeur centrale du projet : un dossier patient unique, accessible entre soignants, qui met fin à la perte des carnets et fait gagner du temps au soignant grâce à l'IA.

**Dans le périmètre du MVP**
- Enregistrement du patient et **identifiant unique** + **carte à QR code**
- **Carte d'urgence** (groupe sanguin, allergies, traitements en cours, contact)
- **Carnet de consultation** (motifs, diagnostics, prescriptions, vaccinations)
- **Application web** pour le personnel soignant + **application mobile** patient (consultation)
- **IA** : numérisation OCR des carnets/ordonnances papier, résumé automatique du dossier, alertes (allergies, interactions, doublons)
- **Rôles, permissions et journal d'accès** ; chiffrement des données
- Déploiement **pilote sur 1 à 2 structures**

**Hors périmètre (phases ultérieures)**
- Carnet de laboratoire et d'imagerie complet, carnet de maternité
- Assistant vocal en langues nationales, analyse prédictive
- Interconnexion ENDOS-BF (DHIS2), extension régionale

**Critères de succès du MVP**
- Un patient peut être enregistré, recevoir une carte QR, et son dossier est retrouvé en < 5 secondes par scan.
- Un soignant saisit une consultation complète en quelques minutes ; l'historique pertinent s'affiche à l'ouverture.
- Un ancien carnet papier est numérisé par OCR et intégré au dossier après validation du soignant.
- Le système fonctionne en lecture même sans connexion, et synchronise au retour du réseau.

---

## 2. Principes directeurs

1. **Aligné FHIR dès le départ** — les entités reprennent les ressources FHIR (Patient, Encounter, Condition…), pour préparer la passerelle vers OpenMRS et l'infrastructure nationale sans réécriture.
2. **Sécurité et confidentialité par conception** — chiffrement, moindre privilège, traçabilité, consentement (cohérent avec la Loi 001-2009).
3. **Pensé pour la connexion intermittente** — couche de données synchronisable, lecture hors ligne.
4. **Centré sur l'usage réel** — l'outil principal est l'application web du soignant ; le patient accède via mobile ou simplement via sa carte QR.
5. **Open source et souveraineté** — composants libres, données hébergées sous contrôle national.
6. **Incréments livrables** — chaque sprint produit une fonctionnalité démontrable.

---

## 3. Architecture technique

### 3.1 Stack recommandée

| Couche | Technologie | Justification |
|---|---|---|
| Backend / API | **Django 5 + Django REST Framework** | Compétence de l'équipe (Python) ; admin, authentification et permissions intégrés ; idéal pour une app orientée données |
| Base de données | **PostgreSQL** | Robuste, relationnel, JSON natif (utile pour champs FHIR), maîtrisé par l'équipe |
| Front web (soignant) | **Vue 3 + Vite** | Compétence de l'équipe ; léger et rapide à démarrer (Angular possible si préféré) |
| Mobile (patient) | **Flutter** | Compétence de l'équipe ; bon support du scan QR et du stockage local |
| OCR / IA | **Tesseract** (`pytesseract`) et/ou **EasyOCR**, en tâche **Celery** | Open source ; s'intègre nativement au backend Python |
| Tâches asynchrones | **Celery + Redis** | OCR, génération de cartes, synthèses, sans bloquer l'API |
| Authentification | **JWT** (`djangorestframework-simplejwt`) | Adapté au web et au mobile |
| Conteneurisation | **Docker / Docker Compose** | Environnements reproductibles dev → pilote |

### 3.2 Vue d'ensemble

```mermaid
flowchart TB
    subgraph Clients
      W["App web soignant<br/>(Vue 3, PWA)"]
      M["App mobile patient<br/>(Flutter)"]
      Q["Carte à QR code"]
    end
    subgraph Backend
      API["API REST<br/>(Django + DRF)"]
      WK["Workers Celery<br/>(OCR, résumés, alertes)"]
      DB[("PostgreSQL<br/>chiffré")]
      FS[("Stockage fichiers<br/>documents scannés")]
    end
    W -->|HTTPS / JWT| API
    M -->|HTTPS / JWT| API
    Q -.->|UUID scanné| W
    API --> DB
    API --> WK
    WK --> DB
    WK --> FS
    API --> FS
    API -. "à terme" .-> FHIR["Passerelle FHIR →<br/>OpenMRS / ENDOS-BF"]
```

> La carte QR ne contient que l'**identifiant** du patient (UUID opaque) ; les données vivent dans le backend chiffré. Une carte perdue se réédite sans perte d'historique.

---

## 4. Modèle de données (aligné FHIR)

Les tables reprennent les ressources FHIR pour faciliter l'interopérabilité future. Champs clés ci-dessous (non exhaustif).

| Entité (table) | Ressource FHIR | Champs principaux |
|---|---|---|
| `Patient` | Patient | uuid, identifiant national (CNIB), nom, prénom, sexe, date de naissance, téléphone, adresse |
| `Practitioner` (User) | Practitioner | uuid, nom, profession, structure, rôle, identifiants de connexion |
| `Organization` | Organization | uuid, nom de la structure, type (CSPS/CMA/CHR/clinique), localisation |
| `Encounter` (Consultation) | Encounter | uuid, patient, praticien, structure, date, motif, statut |
| `Condition` (Diagnostic) | Condition | uuid, encounter, code/libellé, date, statut |
| `MedicationRequest` (Prescription) | MedicationRequest | uuid, encounter, médicament, posologie, durée, prescripteur |
| `Immunization` (Vaccination) | Immunization | uuid, patient, vaccin, date, dose |
| `AllergyIntolerance` | AllergyIntolerance | uuid, patient, substance, gravité, réaction |
| `Observation` | Observation | uuid, patient, type (groupe sanguin, tension…), valeur, date |
| `EmergencyCard` (Carte d'urgence) | Composition | patient, groupe sanguin/rhésus, allergies, traitements, contact à prévenir, donneur d'organes |
| `DocumentReference` | DocumentReference | uuid, patient, fichier, type, source (OCR), statut de validation |
| `Consent` | Consent | uuid, patient, portée, structures autorisées, date |
| `AuditLog` | AuditEvent | utilisateur, action, ressource, date/heure, structure |

### 4.1 Relations principales

```mermaid
erDiagram
    PATIENT ||--o{ ENCOUNTER : "consulte"
    PATIENT ||--|| EMERGENCYCARD : "possède"
    PATIENT ||--o{ ALLERGYINTOLERANCE : "présente"
    PATIENT ||--o{ IMMUNIZATION : "reçoit"
    PATIENT ||--o{ OBSERVATION : "mesure"
    PATIENT ||--o{ DOCUMENTREFERENCE : "archive"
    PATIENT ||--o{ CONSENT : "autorise"
    ENCOUNTER ||--o{ CONDITION : "pose"
    ENCOUNTER ||--o{ MEDICATIONREQUEST : "prescrit"
    PRACTITIONER ||--o{ ENCOUNTER : "réalise"
    ORGANIZATION ||--o{ ENCOUNTER : "héberge"
    PRACTITIONER }o--|| ORGANIZATION : "rattaché à"
```

### 4.2 Illustration (modèle Django aligné FHIR)

```python
class Patient(models.Model):
    uuid = models.UUIDField(default=uuid4, unique=True, editable=False)
    cnib = models.CharField(max_length=32, unique=True, null=True, blank=True)
    nom = models.CharField(max_length=120)
    prenom = models.CharField(max_length=120)
    sexe = models.CharField(max_length=1, choices=SEXE)
    date_naissance = models.DateField()
    telephone = models.CharField(max_length=20, blank=True)
    # ... index sur (nom, prenom, date_naissance) pour la déduplication
```

---

## 5. Identité patient et carte QR

- **Identifiant unique** : chaque patient reçoit un `uuid` interne et, lorsque c'est possible, est rattaché à un identifiant officiel (**CNIB**), à défaut au **numéro de téléphone**. Cela prévient les doublons et prépare le dossier patient national.
- **Déduplication** : à l'enregistrement, recherche automatique sur (nom, prénom, date de naissance) + CNIB/téléphone, avec alerte si un dossier proche existe.
- **Carte QR** : le QR encode uniquement l'`uuid` du patient. Génération à l'émission de la carte (lib `qrcode`), impression sur une carte simple. Le scan (web ou mobile) appelle l'API qui résout l'`uuid` → dossier.
- **Perte de carte** : réédition d'une nouvelle carte pointant vers le même `uuid` ; aucune donnée perdue.

---

## 6. API — principaux points d'entrée (MVP)

REST, JSON, authentification JWT. Nommage proche des ressources FHIR.

| Méthode | Endpoint | Rôle |
|---|---|---|
| POST | `/api/auth/login` | Authentification (retourne JWT) |
| GET/POST | `/api/patients` | Rechercher / créer un patient |
| GET | `/api/patients/{uuid}` | Dossier complet d'un patient |
| GET | `/api/patients/{uuid}/emergency-card` | Carte d'urgence |
| GET/POST | `/api/patients/{uuid}/encounters` | Lister / créer une consultation |
| POST | `/api/encounters/{id}/conditions` | Ajouter un diagnostic |
| POST | `/api/encounters/{id}/prescriptions` | Ajouter une prescription |
| POST | `/api/patients/{uuid}/immunizations` | Ajouter une vaccination |
| POST | `/api/patients/{uuid}/documents` | Téléverser un document (déclenche l'OCR) |
| GET | `/api/patients/{uuid}/summary` | Résumé automatique de l'historique |
| GET | `/api/resolve/{qr_uuid}` | Résoudre un scan QR → patient |
| GET | `/api/sync` | Récupérer les changements pour la synchronisation hors ligne |

---

## 7. Sécurité, rôles et conformité

### 7.1 Matrice des rôles (moindre privilège)

| Rôle | Droits |
|---|---|
| Patient | Lecture de son dossier, gestion de sa carte d'urgence, consentement |
| Médecin / soignant | Création et lecture des consultations, prescriptions, historique (avec consentement) |
| Sage-femme / infirmier | Modules de sa compétence |
| Laborantin | (Phase ultérieure) résultats de laboratoire |
| Administrateur de structure | Gestion des comptes de sa seule structure |
| Autorité sanitaire | Données agrégées et anonymisées uniquement |
| Super-administrateur | Administration technique et supervision |

### 7.2 Mesures techniques
- **Chiffrement en transit** (TLS) et **au repos** (PostgreSQL chiffré / champs sensibles chiffrés au niveau applicatif, AES-256).
- **RBAC** via groupes Django + permissions DRF par ressource ; **données sensibles** (ex. statut sérologique) en permissions renforcées.
- **Journal d'accès** (`AuditLog`) sur chaque lecture/modification d'un dossier.
- **Consentement** du patient requis pour le partage inter-structures.
- **Minimisation** : on ne collecte que le nécessaire ; pseudonymisation pour les exports agrégés.

---

## 8. Mode hors ligne et synchronisation

Le contexte (connexion intermittente) impose une couche de données synchronisable dès la conception.

- **App web soignant** : **PWA** avec service worker — mise en cache du dossier consulté, lecture hors ligne, et **file d'attente** des écritures rejouées au retour du réseau.
- **App mobile patient** : stockage local (SQLite) du dossier et de la carte d'urgence, en lecture seule, rafraîchi à la connexion.
- **Stratégie de synchronisation** : horodatage des modifications, endpoint `/api/sync` (delta depuis la dernière synchro), résolution **dernier écrivain gagne** + trace dans le journal pour audit.
- **Approche par incréments** : lecture hors ligne et écritures en file dès le pilote ; synchronisation multi-postes robuste traitée comme un incrément de durcissement.

```mermaid
sequenceDiagram
    participant S as App soignant (PWA)
    participant L as Cache local
    participant API as API
    S->>L: Saisir consultation (hors ligne)
    L-->>S: Enregistrée localement + mise en file
    Note over S,API: Retour de la connexion
    S->>API: POST file d'attente (consultations)
    API-->>S: Accusés + horodatage serveur
    S->>API: GET /api/sync (delta)
    API-->>S: Changements des autres postes
```

---

## 9. L'IA dans le MVP (réaliste et démontrable)

1. **Numérisation OCR** — le soignant photographie un carnet/ordonnance ; **Tesseract/EasyOCR** (tâche Celery) extrait le texte ; une étape d'**extraction structurée** propose des champs (date, médicament, diagnostic) que **le soignant valide** avant intégration. La validation humaine est essentielle pour la fiabilité.
2. **Résumé automatique** — à l'ouverture d'une consultation, génération d'une synthèse de l'historique pertinent (diagnostics actifs, traitements en cours, allergies, dernières consultations). **Approche par modèle/règles d'abord** (assemblage fiable et gratuit) ; un résumé par LLM open source pourra l'enrichir ensuite.
3. **Alertes cliniques** — à la prescription, vérification **par règles** contre les allergies du patient, une liste curée d'**interactions médicamenteuses** courantes et les doublons. Une base de données médicaments libre (type RxNorm) pourra étendre la couverture.

> Principe : commencer par des composants **fiables et explicables** (règles, modèles), puis introduire l'apprentissage automatique là où il apporte une vraie valeur. L'assistant vocal en langues nationales et l'analyse prédictive restent en phases ultérieures.

---

## 10. Plan d'incréments (sprints de 2 semaines, ≈ 6 mois)

| Sprint | Contenu | Livrable démontrable |
|---|---|---|
| **0 — Socle** | Dépôt, Docker, modèle de données FHIR, authentification + rôles, journal d'accès, CI | Environnement fonctionnel + connexion par rôle |
| **1 — Patient & carte QR** | Enregistrement patient, déduplication, génération + scan de la carte QR | Créer un patient, imprimer/scanner sa carte, ouvrir son dossier |
| **2 — Carte d'urgence** | Saisie et affichage de la carte d'urgence ; accès rapide par scan | Carte d'urgence consultable en un scan |
| **3 — Consultation** | Carnet de consultation : motifs, diagnostics, prescriptions, vaccinations | Saisir et consulter une consultation complète |
| **4 — IA (OCR + résumé)** | Pipeline OCR avec validation, résumé automatique, alertes de base | Numériser un carnet papier ; résumé et alertes à l'ouverture |
| **5 — Mobile & hors ligne** | App mobile patient (lecture + carte d'urgence) ; lecture hors ligne + file de synchro | Patient consulte son dossier sur mobile ; app soignant utilisable hors ligne |
| **6 — Durcissement & pilote** | Chiffrement, sécurité, sauvegardes, formation, jeux de tests | Version pilote déployée sur 1–2 structures |

---

## 11. Environnement de développement et organisation

- **Dépôt** : monorepo Git (dossiers `backend/`, `web/`, `mobile/`, `infra/`) ou trois dépôts séparés, sur GitHub/GitLab.
- **Docker Compose** pour lancer en local API + PostgreSQL + Redis + worker OCR.
- **Tests** : unitaires (pytest côté Django) sur les règles métier (déduplication, alertes, permissions) ; tests d'API.
- **CI** : exécution des tests à chaque push ; lint.
- **Gestion de projet** : tableau Kanban (issues GitHub/Trello), revues de code par paires.
- **Documentation** : ce plan + un `README` d'installation + le schéma de données tenu à jour.

---

## 12. Hébergement et déploiement

- **Conteneurs Docker** pour API, base, worker, front.
- **Environnements** : `dev` (local) → `staging` → `pilote`.
- **Hébergement** : privilégier un hébergeur **régional/national** (souveraineté des données) ; un VPS suffit pour le pilote.
- **Sauvegardes** : sauvegarde quotidienne chiffrée de PostgreSQL et des documents, restauration testée.

---

## 13. Pilote (1 à 2 structures)

- **Préparation** : convention avec la/les structure(s), comptes et rôles créés, postes/tablettes vérifiés.
- **Migration de l'existant** : numérisation OCR progressive des anciens carnets ; le papier reste en secours pendant la transition.
- **Formation** : prise en main du personnel + support de proximité ; identifier un « référent » par structure.
- **Indicateurs de suivi** : nombre de patients enregistrés, temps moyen d'ouverture d'un dossier, taux de consultations saisies, retours des soignants, incidents.

---

## 14. Risques techniques et mesures

| Risque | Mesure |
|---|---|
| Complexité de la synchronisation hors ligne | Démarrer simple (lecture + file d'écriture), durcir par incrément ; horodatage + journal |
| Précision de l'OCR sur écriture manuscrite | Validation humaine obligatoire ; commencer par l'imprimé (ordonnances dactylographiées) |
| Doublons d'identité | Recherche systématique + rattachement CNIB/téléphone |
| Sécurité des données de santé | Chiffrement, RBAC, audit, consentement, sauvegardes testées |
| Adoption par le personnel | Interface simple, formation, minimiser la double saisie |
| Équipement / électricité en zone pilote | Vérifier en amont ; mode hors ligne ; pilote sur structures correctement équipées d'abord |

---

## 15. Après le MVP — passerelle vers l'architecture cible

Le modèle aligné FHIR rend les extensions naturelles :
- **Pont FHIR** : exposer/échanger les ressources avec un serveur **HAPI FHIR**, puis **OpenMRS** et **ENDOS-BF**.
- **Modules** : carnet de laboratoire (OpenELIS), imagerie (DCM4CHEE/PACS), maternité.
- **IA avancée** : assistant vocal en mooré/dioula/fulfuldé, analyse prédictive sur données anonymisées.
- **Échelle** : déploiement multi-structures, puis sous-région (CEDEAO).

---

## 16. Effort et répartition indicative

- **Référent technique (Cédric)** : architecture, backend Django/API, intégration OCR, supervision.
- **Renfort développement** (à mobiliser) : front Vue + mobile Flutter en parallèle.
- **Coordination/logistique (Amidou)** : préparation du pilote, équipement, formation.
- **Qualité/produit (Juliette)** : priorisation, validation clinique des écrans, processus.
- **Durée visée** : ≈ 6 mois jusqu'au pilote, en 7 incréments.

> Ce plan est un document vivant : il sera affiné au fil des sprints et des retours du pilote.
