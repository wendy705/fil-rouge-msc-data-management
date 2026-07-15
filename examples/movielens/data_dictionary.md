# Dictionnaire de données — `movielens`

**Source :** GroupLens MovieLens (+ TMDB pour l'enrichissement) · **Code sujet :** Alt.1 · **Format :** Parquet · **Partition :** `year/month`

| Champ | Type | Unité | Nullable | Exemple | Description | Particularité / piège source |
|---|---|---|---|---|---|---|
| `userId` | int64 | — | non | `1` | Identifiant anonyme de l'utilisateur | Anonymisé par GroupLens ; sans lien avec un compte réel |
| `movieId` | int64 | — | non | `1` | Identifiant MovieLens du film | Clé de jointure avec `movies.csv` / `links.csv` |
| `rating` | float64 | étoiles | non | `4.0` | Note attribuée | Échelle **0.5 → 5.0** par demi-étoiles (10 valeurs) |
| `timestamp_unix` | int64 | s (epoch) | non | `964982703` | Instant de la note (epoch UTC) | **La seule date de référence pour le split train/test** |
| `datetime_utc` | timestamp (UTC) | — | non | `2000-07-30T18:45:03Z` | `timestamp_unix` converti en UTC | — |
| `title` | string | — | oui | `Toy Story (1995)` | Titre du film (jointure `movies.csv`) | Année de sortie incluse dans le texte ; null si film absent de `movies.csv` |
| `genres` | string | — | oui | `Adventure\|Animation\|Comedy` | Genres séparés par `\|` | Valeur `(no genres listed)` possible ; à éclater côté aval |
| `year` | int64 | — | non | `2000` | Année de la note (clé de partition) | Dérivée de `timestamp_unix` (année de la **note**, pas de sortie du film) |
| `month` | int64 | — | non | `7` | Mois de la note (clé de partition) | Dérivé de `timestamp_unix` |

## Champs d'enrichissement TMDB (chemin de code présent — **non exécuté ici**)

Ajoutés par `enrich_with_tmdb()` **si** `TMDB_API_KEY` est renseignée (identifiant `tmdbId` via `links.csv`). Absents de l'échantillon fourni.

| Champ | Type | Description |
|---|---|---|
| `tmdb_release_date` | string (date) | Date de sortie officielle (TMDB) |
| `tmdb_original_language` | string | Langue d'origine (code ISO 639-1) |
| `tmdb_vote_average` | float64 | Note moyenne TMDB (0–10) |
| `tmdb_popularity` | float64 | Score de popularité TMDB |
| `tmdb_runtime` | int64 | Durée en minutes |

## Notes de volumétrie (cet échantillon de démonstration)
- Lignes ingérées : **100 836** notes (jeu `ml-latest-small`)
- Période couverte : **1996-03-29 → 2018-09-24**
- Partitions écrites : **267** sous-dossiers `year=/month=` · taille brute ~5 Mo
- Volume **cible** (échelle M2) : **~32 M notes** (`ml-32m`, ~239 Mo)

## Conventions
- Horodatages en **UTC**.
- `genres` est une chaîne `|`-séparée : la conserver telle quelle en raw, l'éclater en M2/M3.
- La cible ML est la **note** (`rating`) : le split train/test se fait **par date** (`timestamp_unix`) pour ne pas apprendre le futur (voir `known_issues.md`).
