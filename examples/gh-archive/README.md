# Référence M1 — Sujet D · GH Archive

Implémentation de démonstration du sourcing pour le corpus GH Archive (flux
d'événements GitHub publics). Sert d'étalon : elle montre un rendu M1 **conforme
au contrat**, exécutable en direct, sans clé d'API.

## Lancer

```bash
pip install -r ../../requirements.txt
python ingest_gh_archive.py --date 2024-01-15 --hours 15 --max-events 5000
```

Aucune clé requise : les fichiers horaires sont servis en HTTP public à des URLs
prévisibles. Produit dans `sample_output/` : les Parquet partitionnés
`year/month/day`, un échantillon (`gh-archive_sample.parquet`), et le `MANIFEST.json`.

- `--hours` accepte plusieurs heures : `--hours 0,1,2` (⚠ **sans zéro initial**,
  l'URL est `AAAA-MM-JJ-H.json.gz`, ex. `2024-01-15-3.json.gz`).
- `--max-events` plafonne l'écriture pour garder l'empreinte committée petite.
  Enlever le plafond (valeur haute) pour ingérer une heure entière (~266 k evts).

## Ce que cette référence démontre (grille M1)

| Critère de la grille M1 | Comment c'est illustré ici |
|---|---|
| Pipeline reproductible | Une commande, aucun secret ; `net.get` gère retries/backoff sur 429/5xx/réseau. |
| Gestion des spécificités de la source | Fichiers **gzip JSONL horaires** décompressés en mémoire ; **lacunes horaires** (404) journalisées et sautées sans planter. |
| Volumétrie amorcée | Échantillon réel ingéré ; volume cible ~107 M/mois documenté dans le MANIFEST. |
| Sortie documentée | Parquet typé + `data_dictionary.md` + `known_issues.md` + `MANIFEST.json`. |

## Format de la source

`https://data.gharchive.org/AAAA-MM-JJ-H.json.gz` — un fichier **par heure**,
gzip d'un JSON **newline-delimited** (un événement GitHub public par ligne :
`PushEvent`, `PullRequestEvent`, `IssuesEvent`, `WatchEvent`…). On aplatit un
sous-ensemble utile (voir `data_dictionary.md`) : le `payload` brut imbriqué
reste énorme et hétérogène, on ne garde que ce qui sert la modélisation M3.

## Amorçage de l'historique complet (~3,1 Md événements)

Le téléchargement horaire convient à quelques heures/jours. Pour l'historique
complet, le dataset public BigQuery `githubarchive` est la voie recommandée —
avec **discipline de coût stricte** (facturation à l'octet scanné) :

```sql
-- Tables partitionnées par JOUR : ne scanner QUE les jours voulus.
-- Projection de colonnes EXPLICITE — JAMAIS SELECT *.
SELECT id, type, actor.login AS actor_login, repo.name AS repo_name, created_at
FROM `githubarchive.day.20240115`
WHERE type IN ('PullRequestEvent', 'WatchEvent', 'IssuesEvent')
```

Pour une plage : itérer sur les tables `githubarchive.day.YYYYMMDD`, ou utiliser
les tables mensuelles `githubarchive.month.YYYYMM`. Un `SELECT *` sur un mois
lit des dizaines de Go pour rien.

## Les pièges à transmettre à M2/M3

- **Lacunes horaires** : ne pas supposer 24 fichiers/jour — certaines heures
  manquent (géré par skip ici).
- **Déséquilibre de classes** : `PushEvent` écrase tout (~64 %) ; les classes
  utiles (`WatchEvent`, `IssuesEvent`…) sont minoritaires → rééchantillonnage /
  pondération en M3.
- **Fuite temporelle** (jumeau du sujet HN) : les étoiles s'accumulent via les
  futurs `WatchEvent` → **split par `created_at`**, features gelées à l'instant
  de l'événement.

Tout est détaillé dans `known_issues.md`.

## Ce que reçoit M2

Le dossier conforme au §7 du contrat : `raw/gh-archive/year=/month=/day=/…parquet`,
`MANIFEST.json`, `data_dictionary.md`, `known_issues.md`, échantillon versionné.
M2 peut partitionner, nettoyer et passer à l'échelle sans rouvrir ce code.
