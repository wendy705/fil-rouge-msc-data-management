# Référence M1 — Sujet B · OpenAQ

Implémentation de démonstration du sourcing pour la qualité de l'air OpenAQ. Sert
d'étalon : elle montre un rendu M1 **conforme au contrat**, avec le code d'API réel
complet.

> ⚠ **NON EXÉCUTÉ ICI.** Le chemin API réel nécessite une **clé gratuite**
> `OPENAQ_API_KEY` (60 req/min, en-tête `X-API-Key`). Le chemin **bulk** nécessite
> `boto3` (non installé dans cet environnement) pour l'archive **S3 publique**.
> À défaut de clé, le script génère un **échantillon SYNTHÉTIQUE** (structure
> uniquement, **pas des mesures réelles**) pour amorcer M2 sur la bonne forme.

## Lancer

```bash
pip install -r ../../requirements.txt        # + décommenter boto3 pour le bulk S3

# 1) échantillon SYNTHÉTIQUE (aucune clé — ce qui a produit sample_output/) :
python ingest_openaq.py --synthetic

# 2) ingestion RÉELLE via l'API v3 (nécessite la clé gratuite) :
export OPENAQ_API_KEY="votre_cle"            # Windows : setx OPENAQ_API_KEY "votre_cle"
python ingest_openaq.py --countries FR,IT,DE --max-pages 2
```

Produit dans `sample_output/` : les Parquet partitionnés `country/date`, un
échantillon (`openaq_sample.parquet`), et le `MANIFEST.json`.

**La clé n'est jamais committée** : elle est lue depuis la variable d'environnement
`OPENAQ_API_KEY` (fichier `.env` git-ignoré). `config/sources.yml` ne contient que
des paramètres non sensibles (pays, polluants, plages de dates).

## Ce que cette référence démontre (grille M1)

| Critère de la grille M1 | Comment c'est illustré ici |
|---|---|
| Pipeline reproductible | Une commande ; `net.get_json` gère retries/backoff ; échantillon **déterministe** (`random.seed(42)`). |
| Gestion des spécificités de la source | Auth `X-API-Key` + `RateLimiter(per_minute=60)` + `net.paginate` ; **bulk via S3 non signé** (`download_bulk_s3`). |
| Volumétrie amorcée | Échantillon au schéma cible ; volume cible **2+ Md mesures / 141 pays** documenté dans le MANIFEST. |
| Sortie documentée | Parquet typé + `data_dictionary.md` + `MANIFEST.json` + `known_issues.md`. |

## Deux chemins d'extraction

1. **API v3 (incrémental / récent)** — `/v3/locations` puis
   `/v3/sensors/{id}/measurements`, authentifié par `X-API-Key`, plafonné à
   **60 req/min** (`RateLimiter`). Convient aux tests et au flux récent.
2. **Archive S3 publique (bulk / historique)** — bucket `openaq-data-archive`,
   partitionné `locationid=/year=/month=`, en **accès NON SIGNÉ** (`boto3` +
   `Config(signature_version=UNSIGNED)`, aucune clé AWS). C'est **le seul** chemin
   viable pour les extractions massives (le quota API l'interdit). Voir
   `download_bulk_s3()` dans `ingest_openaq.py`.

## Les pièges à transmettre à M2/M3

- **Licence PAR FOURNISSEUR** : `provider` porte la licence ; **attribution
  obligatoire**, surtout pour une app publique. À conserver jusqu'au produit final.
- **Unités hétérogènes** (`µg/m³` vs `ppm`/`ppb`) → **normaliser** avant tout ML.
- **Lacunes, fuseaux, capteurs hétérogènes** → nettoyage lourd (voir
  `known_issues.md`). Horodatage toujours en **UTC**.
- **Tâche ML visée** : prévision de concentration (PM2.5/NO2/O3) à N heures ;
  classification de dépassement de seuil OMS.

## Ce que reçoit M2

Le dossier conforme au §7 du contrat : `data/raw/openaq/country=/date=/…parquet`,
`MANIFEST.json`, `data_dictionary.md`, `known_issues.md`, échantillon versionné. M2
peut partitionner, normaliser (unités, fuseaux) et passer à l'échelle **via S3**
sans rouvrir ce code.

> **Rappel honnêteté :** l'échantillon fourni est **synthétique** (généré, fictif).
> Il fixe la forme ; les mesures réelles s'obtiennent avec la clé API (et/ou S3).
