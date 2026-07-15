# Référence M1 — Sujet E · GDELT 2.0 Event Database

Implémentation de démonstration du sourcing pour le corpus GDELT 2.0 — le sujet le
plus ambitieux du fil rouge (niveau **AVANCÉ**). Sert d'étalon : elle montre un rendu
M1 **conforme au contrat**, exécutable en direct sur le **vrai flux temps réel**.

## Lancer

```bash
pip install -r ../../requirements.txt
python ingest_gdelt.py --limit 5000
```

Aucune clé requise (fichiers CSV publics, licence libre avec attribution). Produit
dans `sample_output/` : les Parquet partitionnés `year/month/day`, un échantillon
(`gdelt_sample.parquet`), et le `MANIFEST.json`.

> Mode hors ligne (pas d'accès réseau) : `python ingest_gdelt.py --offline`
> génère un échantillon **synthétique** clairement étiqueté (au bon schéma).

## Le flux GDELT en une image

```
lastupdate.txt  ──►  3 lignes : export / mentions / gkg   (rafraîchi toutes les 15 min)
   │                 « taille  hash  URL »
   └─► on prend la ligne *.export.CSV.zip
        └─► download zip ──► unzip en mémoire ──► CSV TAB-séparé, SANS en-tête, ~61 col.
             └─► on nomme les 61 colonnes (codebook CAMEO) ──► sous-ensemble clé typé
                  └─► Parquet partitionné year/month/day (sur DATEADDED)
```

## Ce que cette référence démontre (grille M1)

| Critère de la grille M1 | Comment c'est illustré ici |
|---|---|
| Pipeline reproductible | Une commande, aucune clé ; `net.get` gère retries/backoff ; repli synthétique si réseau coupé. |
| Gestion des spécificités de la source | ~61 colonnes **sans en-tête** nommées explicitement (codebook CAMEO) ; débit public respecté (`RateLimiter(min_interval=5)`). |
| Volumétrie amorcée | Lot temps réel réel ingéré ; volume cible **100 M+ événements / plusieurs To** documenté au MANIFEST. |
| Sortie documentée | Parquet typé + `data_dictionary.md` + `known_issues.md` + `MANIFEST.json`. |

## Deux dates, ne pas les confondre

- `SQLDATE` = date de l'**événement** (`YYYYMMDD`) — peut remonter à des années.
- `DATEADDED` = instant d'**ajout au flux** (`YYYYMMDDHHMMSS`, UTC) — le « temps réel ».

On **partitionne sur `DATEADDED`** : un lot 15 min tient dans une seule partition
propre et idempotente. `SQLDATE` reste conservé en colonne pour l'analyse par date
d'événement en aval. Détails dans `known_issues.md` (point 3).

## Amorçage de l'historique complet (100 M+ événements)

Le flux CSV ne sert que le présent (fichiers 15 min) ; l'API DOC couvre une fenêtre
glissante ~3 mois. Pour l'historique complet, requête BigQuery **bornée** (discipline
coût — la table fait plusieurs To, **jamais `SELECT *`**) :

```sql
SELECT GLOBALEVENTID, SQLDATE, Actor1CountryCode, Actor2CountryCode,
       EventCode, QuadClass, GoldsteinScale, NumMentions, AvgTone,
       ActionGeo_CountryCode, ActionGeo_Lat, ActionGeo_Long, DATEADDED, SOURCEURL
FROM `gdelt-bq.gdeltv2.events`
WHERE _PARTITIONTIME >= TIMESTAMP('2024-01-01')   -- borne = coût maîtrisé
  AND QuadClass = 4                                -- ex. conflits matériels
```

Puis on ne streame que le nouveau via `lastupdate.txt` (comme ici).

## Le piège à transmettre à M3 (biais de couverture)

GDELT mesure la **couverture médiatique** d'événements, **pas la vérité terrain**.
`NumMentions` / `AvgTone` = combien de fois et sur quel ton la presse en parle,
biaisé vers les pays sur-couverts et l'anglophone. Toute cible ML (volume de
conflits, escalade, sentiment par pays) est un **signal de couverture**, jamais un
fait avéré. Documenté dans `data_dictionary.md` et `known_issues.md` (point 1).

## Ce que reçoit M2

Le dossier conforme au §7 du contrat : `sample_output/raw/gdelt/year=/month=/day=/…parquet`,
`MANIFEST.json`, `data_dictionary.md`, `known_issues.md`, échantillon versionné. M2
peut partitionner, nettoyer et passer à l'échelle (BigQuery / Spark) sans rouvrir ce
code.

## Licence / attribution

GDELT est libre d'usage moyennant attribution : **« The GDELT Project »**.
