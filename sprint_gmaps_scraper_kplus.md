# Sprint — GMaps Scraper · KPlus Lead Gen
> Prospection cabinets de kinésithérapie au Maroc · Export CSV/Excel

**Stack** : Python · Playwright · Flask · pandas · openpyxl · BeautifulSoup · httpx · rapidfuzz  
**Durée** : 4 semaines  
**Total** : 66 points · 7 epics · 24 user stories

---

## Résumé

| Indicateur | Valeur |
|---|---|
| Story points | 66 |
| User stories | 24 |
| Epics | 7 |
| Colonnes export | 38 |
| Durée sprint | 4 semaines |

---

## Stack technique

| Composant | Outil |
|---|---|
| Scraper principal | Playwright + Python |
| Anti-bot | playwright-stealth |
| Enrichissement web | httpx + BeautifulSoup4 |
| Détection floue | rapidfuzz |
| Interface | Flask + Jinja2 |
| Export | pandas + openpyxl |
| Config régions | regions.json |
| Queue / async | asyncio / Celery |

---

## Epic 1 — Setup & Architecture · 8 pts

### US-01 · Project scaffold & dépendances · 2 pts

**En tant que** développeur, je veux une structure de projet claire afin de démarrer le développement sans ambiguïté.

**Tâches :**
- Créer la structure `scraper/` `ui/` `export/` `config/`
- `requirements.txt` : playwright, pandas, openpyxl, flask, playwright-stealth
- Script `install.sh` + `playwright install chromium`

---

### US-02 · Config régions Maroc (regions.json) · 3 pts

**En tant que** utilisateur, je veux un fichier de configuration listant toutes les régions, villes et types d'établissements afin de couvrir l'ensemble du marché cible KineSuite.

**Tâches :**
- JSON structuré par région → liste de villes avec coordonnées GPS
- 6 query templates par ville (couvre kinésithérapie + centres d'amincissement) :
  - `"cabinet kinésithérapie {ville}"`
  - `"centre amincissement {ville}"`
  - `"clinique kinésithérapie {ville}"`
  - `"centre de rééducation {ville}"`
  - `"rééducation fonctionnelle {ville}"`
  - `"centre kiné {ville}"`
- Coordonnées GPS par ville pour le bias de recherche Google Maps
- Déduplication par `place_id` obligatoire (un même établissement peut apparaître dans plusieurs queries)

---

### US-03 · Système de checkpoint & logs · 3 pts

**En tant que** utilisateur, je veux que le scraper puisse reprendre après une interruption afin de ne pas perdre le travail déjà effectué.

**Tâches :**
- Sauvegarder les URLs déjà scrapées dans `checkpoint.json`
- Reprendre un scraping interrompu sans doublons
- Logging structuré (Rich ou loguru)

---

## Epic 2 — Scraper Core · Google Maps · 16 pts

### US-04 · Search & scroll résultats Google Maps · 5 pts

**En tant que** système, je veux rechercher des cabinets de kiné sur Google Maps et collecter tous les liens de fiches afin d'alimenter le pipeline d'extraction.

**Tâches :**
- Lancer une recherche Google Maps avec la query configurée
- Scroller le panneau gauche jusqu'à *"Vous avez atteint la fin de la liste"*
- Collecter tous les liens `place/` présents sur la page

---

### US-05 · Extraction données par fiche · 5 pts

**En tant que** système, je veux extraire toutes les données disponibles de chaque fiche Google Maps afin de construire une base de leads complète et qualifiée pour KineSuite.

**Tâches :**
- Nom, adresse complète, ville, région
- Téléphone (normalisé `+212...`), site web, URL Google Maps, place_id
- Note /5, nombre d'avis
- Coordonnées GPS (latitude / longitude depuis l'URL)
- Horaires d'ouverture (jours + heures)
- Présence photos (booléen `has_photo`)
- Statut ouverture (Ouvert / Fermé temporairement / Fermé définitivement)
- `has_online_booking` : détecter le bouton "Réserver" ou "Prendre RDV" sur la fiche Google Maps
- `owner_replies_reviews` : détecter si le propriétaire répond aux avis (section avis de la fiche)
- `nb_thérapeutes_brut` : extraire les mentions d'équipe dans la description Google Maps
- Date de scraping, source query

---

### US-06 · Anti-détection & robustesse · 3 pts

**En tant que** développeur, je veux que le scraper contourne les protections anti-bot de Google afin d'éviter les blocages et les CAPTCHA.

**Tâches :**
- `playwright-stealth` pour masquer les traces d'automation
- Délais aléatoires entre 1.5s et 4s entre les actions
- Rotation user-agent + viewport randomisé
- Retry automatique sur timeout / erreur réseau

---

### US-07 · Déduplication & nettoyage données · 3 pts

**En tant que** utilisateur, je veux que le fichier exporté ne contienne aucun doublon et des données propres afin de faciliter la prospection.

**Tâches :**
- Déduplication par `place_id` extrait de l'URL Google Maps
- Fallback : fuzzy match nom + adresse (Levenshtein)
- Normalisation téléphone au format marocain `+212...`

---

## Epic 3 — Interface dynamique par région · 8 pts

### US-08 · UI Flask · sélecteur région/ville · 3 pts

**En tant que** utilisateur, je veux sélectionner les régions et villes à scraper via une interface web afin de cibler ma prospection géographiquement.

**Tâches :**
- Checkboxes groupées par région (chargées depuis `regions.json`)
- Tout sélectionner / tout désélectionner par région
- Champ "query personnalisée" optionnel

---

### US-09 · Progression temps réel (SSE) · 5 pts

**En tant que** utilisateur, je veux voir la progression du scraping en temps réel afin de savoir où en est le traitement.

**Tâches :**
- Barre de progression par région en cours (Server-Sent Events)
- Compteur de leads trouvés en live
- Bouton Stop / Pause

---

## Epic 4 — Export CSV / Excel · 4 pts

### US-10 · Export CSV + Excel 38 colonnes · 2 pts

**En tant que** commercial, je veux exporter les leads dans un fichier Excel structuré avec toutes les colonnes afin de démarrer la prospection immédiatement.

**Colonnes — Identité & localisation (8) :**
`nom_cabinet` · `adresse` · `ville` · `region` · `latitude` · `longitude` · `place_id` · `url_gmaps`

**Colonnes — Contact direct (6) :**
`telephone` · `site_web` · `email` · `instagram` · `facebook` · `horaires`

**Colonnes — Signaux bruts Google Maps (7) :**
`note_google` · `nb_avis` · `has_photo` · `statut_ouverture` · `has_online_booking` · `owner_replies_reviews` · `nb_thérapeutes_brut`

**Colonnes — Enrichissement site web (4) :**
`has_website` · `has_patient_portal` · `competitor_detected` · `enrichment_status`

**Colonnes — Scoring & ciblage KineSuite (7) :**
`score_digital` · `fit_kinesuite` · `type_etablissement` · `segment_taille` · `nb_thérapeutes_estimé` · `mentions_techniques_kine` · `plan_cible`

**Colonnes — Analyse & priorisation (4) :**
`priorite` · `revenu_mensuel_estimé` · `date_scraping` · `source_query`

**Colonnes — Prospection (vides, remplissage manuel) (6) :**
`statut_prospect` · `canal_contact` · `nom_interlocuteur` · `date_premier_contact` · `date_dernier_contact` · `commentaire`

**Tâches :**
- En-têtes colorés par groupe (openpyxl fill — 7 couleurs distinctes)
- Colonnes auto-width
- Onglet `Leads` + onglet `Stats` (voir US-19)
- Validation de cellule sur `statut_prospect` : liste déroulante (Nouveau / Contacté / Intéressé / Démo planifiée / Refus / Client)
- Validation de cellule sur `plan_cible` : liste déroulante (Gold / Agent)
- Gel de la première ligne (freeze pane)

---

### US-11 · Téléchargement depuis l'UI Flask · 2 pts

**En tant que** utilisateur, je veux télécharger le fichier Excel généré directement depuis l'interface web afin de récupérer les leads sans manipuler le serveur.

**Tâches :**
- Route `/export` → stream du fichier Excel en réponse HTTP
- Bouton "Télécharger" affiché dans l'interface après la fin du scraping
- Nom de fichier horodaté : `leads_kine_YYYY-MM-DD.xlsx`

---

## Epic 5 — Enrichissement secondaire · 10 pts

### US-12 · Scraping email depuis site web · 3 pts

**En tant que** système, je veux extraire l'adresse email de contact depuis le site web du cabinet afin d'ouvrir un canal de prospection supplémentaire.

**Tâches :**
- Pour chaque lead avec `site_web` renseigné, faire une requête httpx
- Parser le HTML (BeautifulSoup) — chercher `mailto:`, balises `<a>`, page `/contact`
- Fallback Playwright si le site est une SPA (JS-only)
- Stocker dans la colonne `email`, laisser vide si non trouvé

---

### US-13 · Extraction liens réseaux sociaux · 3 pts

**En tant que** système, je veux détecter les profils Instagram et Facebook du cabinet afin d'ouvrir des canaux de prospection alternatifs.

**Tâches :**
- Parser le HTML du site web : détecter les liens `instagram.com/` et `facebook.com/`
- Chercher aussi les icônes réseaux dans le footer (href + aria-label)
- Stocker dans les colonnes `instagram` et `facebook`

---

### US-14 · Rate limiting & gestion erreurs enrichissement · 2 pts

**En tant que** développeur, je veux que l'enrichissement soit robuste et respectueux afin d'éviter les blocages et les erreurs silencieuses.

**Tâches :**
- Délai 1–2s entre chaque requête httpx
- Timeout 8s par site — skip si dépassé
- Log des sites inaccessibles (404, SSL error, timeout) dans `enrichment_errors.log`
- Retry 1× sur timeout réseau

---

### US-15 · Merge résultats enrichissement dans le dataset · 2 pts

**En tant que** système, je veux fusionner toutes les données enrichies avec le dataset principal afin d'avoir un fichier unique et complet.

**Tâches :**
- Jointure sur `place_id`
- Ne pas écraser les valeurs déjà renseignées
- `competitor_detected` : détecter dans le HTML du site des mentions de logiciels concurrents (Doctolib, Weda, Kiné+, "logiciel de gestion", "espace patient", "portail patient existant")
- `has_patient_portal` : détecter un espace patient connecté ou formulaire de prise de RDV sur le site
- Indicateur `enrichment_status` : `done` / `no_website` / `failed`

---

## Epic 6 — Scoring & priorisation · 9 pts

### US-16 · Calcul score_digital (0–10) · 3 pts

**En tant que** commercial, je veux un score de maturité digitale par cabinet afin d'identifier en priorité ceux qui ont le plus besoin de KPlus.

**Formule :**
```
score_digital =
  has_website  × 3.0
  + min(nb_avis / 20, 3.0)
  + note_google × 0.4
  + has_photo   × 0.6
  + has_social  × 1.0
→ score 0–10, arrondi à 1 décimale
```

> Plus le score est **bas**, plus le cabinet est une **opportunité prioritaire** pour KPlus.

**Tâches :**
- Implémenter la formule dans le module `scoring.py`
- Gérer les valeurs manquantes (note absente → 0, avis absent → 0)
- Colonne `score_digital` ajoutée au DataFrame

---

### US-17 · Détection segment_taille · 2 pts

**En tant que** commercial, je veux connaître la taille estimée du cabinet afin d'adapter mon pitch et mon pricing.

**Heuristique :**
- Nom contient `Clinique` / `Centre` / `Pôle` → `Clinique`
- `nb_avis > 200` → `Clinique` (override)
- `nb_avis > 50` → `Cabinet groupe`
- Sinon → `Solo`

**Tâches :**
- Implémenter dans `scoring.py`
- Colonne `segment_taille` : `Solo` / `Cabinet groupe` / `Clinique`

---

### US-18 · Calcul priorité lead · 2 pts

**En tant que** commercial, je veux une priorisation Haute / Moyenne / Faible calculée automatiquement afin de traiter les meilleurs leads en premier.

**Règles (basées sur fit_kinesuite — voir US-23) :**

| Condition | Priorité |
|---|---|
| `fit_kinesuite ≥ 7` ET `statut_ouverture = Ouvert` ET `competitor_detected = False` | **Haute** |
| `fit_kinesuite ≥ 4` ET `statut_ouverture = Ouvert` | **Moyenne** |
| Sinon | **Faible** |

**Tâches :**
- Implémenter dans `scoring.py` (dépend de US-23)
- Colonne `priorite` : `Haute` / `Moyenne` / `Faible`

---

### US-19 · Onglet Stats dans le fichier Excel · 2 pts

**En tant que** commercial, je veux un onglet de synthèse dans le fichier Excel afin d'analyser la distribution des leads sans ouvrir un outil tiers.

**Tâches :**
- Onglet `Stats` avec tableau croisé : Région × Priorité (nb de leads)
- Tableau croisé : type_etablissement × plan_cible (Gold / Agent)
- Distribution du score `fit_kinesuite` par région (min / moy / max)
- Total de leads par région, par segment_taille, par priorité
- % de leads avec téléphone / email / site web renseignés
- % de leads avec `competitor_detected = True` (marché déjà équipé)

---

## Epic 7 — Ciblage produit KineSuite · 11 pts

### US-20 · Détection type_etablissement · 2 pts

**En tant que** commercial, je veux connaître le type exact de chaque établissement afin d'adapter mon pitch au profil de la cible.

**Heuristique (par ordre de priorité) :**
- Catégorie Google Maps = "Centre d'amincissement" → `Centre amincissement`
- Nom contient `Clinique` / `Centre de rééducation` / `Pôle` → `Clinique rééducation`
- Nom contient `Centre` / `Complexe` → `Centre kiné`
- Source query = `"centre amincissement {ville}"` → `Centre amincissement`
- Sinon → `Cabinet kiné`

**Tâches :**
- Implémenter dans `scoring.py`
- Colonne `type_etablissement` : `Cabinet kiné` / `Centre kiné` / `Clinique rééducation` / `Centre amincissement`

---

### US-21 · Estimation nb_thérapeutes · 3 pts

**En tant que** commercial, je veux estimer le nombre de thérapeutes par cabinet afin de déterminer le plan KineSuite approprié (Gold vs Agent).

**Sources d'extraction (par priorité) :**
1. Description Google Maps : chercher "notre équipe de X kinésithérapeutes", prénoms multiples
2. Section "À propos" sur le site web : mentions de "nos thérapeutes", "notre équipe"
3. Avis clients : présence de prénoms différents de thérapeutes cités
4. Fallback heuristique : `nb_avis > 200` → estimé ≥ 3 thérapeutes

**Tâches :**
- Module `therapist_estimator.py` avec les 4 niveaux de sources
- Colonne `nb_thérapeutes_estimé` : entier (1 si solo, 2–4 si groupe, 5+ si clinique)
- Colonne `therapist_confidence` : `high` / `medium` / `estimated`

---

### US-22 · Détection mentions_techniques_kine · 2 pts

**En tant que** commercial, je veux savoir quelles techniques un cabinet pratique afin de valoriser dans le pitch les 16 techniques supportées par KineSuite.

**Liste de détection (16 techniques KineSuite) :**
Mulligan · Maitland · Mobilisation spécifique · Cupping · Ventouses · Dry Needling · Puncture sèche · Technique myotensive · Correction posturale · Étirements · Tecar · Scraping · Crochetage · Ondes de choc · Tissus profonds · Renforcement musculaire

**Tâches :**
- Scanner description Google Maps + site web avec rapidfuzz (seuil similarité ≥ 85%)
- Colonne `mentions_techniques_kine` : liste séparée par virgules (ex: `Mulligan, Tecar, Dry Needling`)
- Colonne `nb_techniques_détectées` : entier (0–16)

---

### US-23 · Score fit_kinesuite (0–10) · 2 pts

**En tant que** commercial, je veux un score d'adéquation produit-marché par lead afin de prioriser les cabinets qui ont le plus besoin de KineSuite.

**Formule :**
```
fit_kinesuite =
  (nb_thérapeutes_estimé ≥ 2)           × 2.5
  + (type IN amincissement, clinique)    × 1.5
  + min(nb_techniques_détectées / 2, 2.0)
  + (owner_replies_reviews = True)       × 1.0
  + (has_online_booking = False)         × 1.0
  + (competitor_detected = False)        × 1.0
  + (statut_ouverture = "Ouvert")        × 1.0
→ score 0–10, arrondi à 1 décimale
```

> Plus le score est **élevé**, meilleur est le fit avec KineSuite.

**Tâches :**
- Implémenter dans `scoring.py` (dépend de US-20, US-21, US-22)
- Gérer les valeurs manquantes (champ absent → contribution = 0)
- Colonne `fit_kinesuite` ajoutée au DataFrame

---

### US-24 · Calcul plan_cible & revenu_mensuel_estimé · 2 pts

**En tant que** commercial, je veux connaître le plan KineSuite recommandé et le potentiel de revenu estimé de chaque lead afin de prioriser la prospection à plus forte valeur.

**Logique plan_cible :**
| Condition | Plan |
|---|---|
| `nb_thérapeutes_estimé ≥ 5` OU `type = Clinique` OU `nb_avis > 200` | **Agent (799 MAD/mois)** |
| Sinon | **Gold (499 MAD/mois)** |

**Formule revenu_mensuel_estimé :**
```
revenu_mensuel_estimé = nb_avis × 0.3 × 200 MAD
(proxy heuristique — à utiliser avec précaution)
```

**Tâches :**
- Implémenter dans `scoring.py`
- Colonne `plan_cible` : `Gold` / `Agent`
- Colonne `revenu_mensuel_estimé` : entier MAD

---

## Ordre de développement recommandé

```
US-01 → US-02 → US-03                          (setup)
→ US-04 → US-05 → US-06 → US-07               (scraper core)
→ US-08 → US-09                                (interface)
→ US-12 → US-13 → US-14 → US-15              (enrichissement)
→ US-20 → US-21 → US-22                        (ciblage produit)
→ US-16 → US-17 → US-23 → US-24 → US-18 → US-19  (scoring)
→ US-10 → US-11                                (export final)
```

> Scoring et ciblage produit après enrichissement — `fit_kinesuite` dépend de `competitor_detected` (US-15) et des techniques détectées (US-22).

---

## Notes techniques

- **Anti-détection (US-06)** : étape la plus critique. Google Maps détecte très bien les bots — `playwright-stealth` + délais aléatoires est non-négociable.
- **Checkpoint (US-03)** : un scraping "Maroc entier" × 6 queries peut durer 6–10 heures — la reprise sans relance complète est indispensable.
- **Place ID** : extrait depuis l'URL Google Maps (`/maps/place/.../data=...`), c'est l'identifiant de déduplication le plus fiable — encore plus critique avec 6 queries qui génèrent des doublons.
- **Enrichissement (US-12/13)** : httpx pour sites statiques, Playwright en fallback pour SPA. Délai 1–2s entre requêtes.
- **rapidfuzz (US-22)** : utiliser `fuzz.partial_ratio` pour la détection des techniques avec variations orthographiques (ventouses/cupping, crochetage/scraping). Seuil recommandé : 85%.
- **score_digital vs fit_kinesuite** : `score_digital` mesure l'absence de digital (opportunité générique). `fit_kinesuite` mesure l'adéquation avec KineSuite spécifiquement. Utiliser `fit_kinesuite` pour la priorisation, `score_digital` pour le contexte.
- **competitor_detected (US-15)** : mots-clés à chercher dans le HTML — "Doctolib", "Weda", "logiciel de gestion", "espace patient", "portail patient", "mon compte patient", "réserver en ligne". Lead froid si détecté — à placer en Faible priorité sauf si `fit_kinesuite ≥ 8`.
- **revenu_mensuel_estimé** : heuristique uniquement, ne jamais citer ce chiffre tel quel en prospection.
- **Onglet Stats (US-19)** : tableau croisé région × plan_cible pour visualiser la répartition Gold/Agent et concentrer l'effort sur les régions à forte densité Agent.

