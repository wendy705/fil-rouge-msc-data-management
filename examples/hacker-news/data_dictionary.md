# Dictionnaire de données — `hacker-news`

**Source :** Hacker News API Firebase · **Code sujet :** C · **Format :** Parquet · **Partition :** `year/month`

| Champ | Type | Unité | Nullable | Exemple | Description | Particularité / piège source |
|---|---|---|---|---|---|---|
| `id` | int64 | — | non | `48919363` | Identifiant unique de l'item | Monotone croissant ≈ ordre temporel |
| `type` | string | — | non | `story` | Type d'item | Filtré sur `story` à l'ingestion (ignore comment/job/poll) |
| `by` | string | — | oui | `bilsbie` | Auteur | Null si compte supprimé |
| `time_unix` | int64 | s (epoch) | non | `1784548166` | Date de publication (epoch UTC) | **La seule date de référence pour le split train/test** |
| `datetime_utc` | timestamp (UTC) | — | non | `2026-07-15T11:46:06Z` | `time_unix` converti en UTC | — |
| `title` | string | — | oui | `Jurassic Park computers…` | Titre du post | Anglophone, communautaire → non représentatif |
| `url` | string | — | oui | `https://…` | Lien externe | Null pour les « Ask HN » (texte seul) |
| `score` | int64 | points | oui | `600` | Score **observé à l'extraction** | ⚠ **CIBLE, pas feature** — s'accumule dans le temps |
| `descendants` | int64 | commentaires | oui | `146` | Nb de commentaires **à l'extraction** | ⚠ Idem : cible potentielle, pas entrée |
| `year` | int64 | — | non | `2026` | Année (clé de partition) | Dérivée de `time_unix` |
| `month` | int64 | — | non | `7` | Mois (clé de partition) | Dérivée de `time_unix` |

## Notes de volumétrie (cet échantillon de démonstration)
- Lignes ingérées : **39** (flux « top » récent)
- Période couverte : **2026-07-10 → 2026-07-15**
- Taille : ~11 Ko
- Volume **cible** (échelle M2) : **~48 M items** depuis 2006 via BigQuery `bigquery-public-data.hacker_news`

## Conventions
- Horodatages en **UTC**.
- `score` / `descendants` sont des **cibles** : toute analyse prédictive doit figer les features à l'instant `time_unix` (anti-fuite temporelle — voir `known_issues.md`).
