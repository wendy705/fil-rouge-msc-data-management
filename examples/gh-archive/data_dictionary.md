# Dictionnaire de données — `gh-archive`

**Source :** GH Archive (fichiers JSON gzip horaires, HTTP sans auth) · **Code sujet :** D · **Format :** Parquet · **Partition :** `year/month/day`

| Champ | Type | Unité | Nullable | Exemple | Description | Particularité / piège source |
|---|---|---|---|---|---|---|
| `id` | string | — | non | `34834865479` | Identifiant unique de l'événement | Chaîne numérique (peut dépasser int32) → gardé en `string` |
| `type` | string | — | non | `PushEvent` | Type d'événement GitHub | ⚠ Très **déséquilibré** : `PushEvent` ≈ 2/3 des lignes (voir `known_issues.md`) |
| `actor_login` | string | — | oui | `dependabot[bot]` | Login de l'acteur (`actor.login`) | Beaucoup de bots (`[bot]`) → à filtrer selon la tâche |
| `repo_name` | string | — | oui | `org/dépôt` | Nom du dépôt (`repo.name`), forme `org/nom` | Peut être renommé/supprimé plus tard (identité non stable dans le temps) |
| `created_at` | timestamp (UTC) | — | non | `2024-01-15T15:00:00Z` | Instant de l'événement | **Déjà en UTC** (suffixe `Z`) ; **seule date de référence pour le split train/test** |
| `action` | string | — | oui | `closed` | `payload.action` | **Null** pour les types sans action (`PushEvent`, `CreateEvent`…) ; renseigné pour PR/Issues/… |
| `pr_merged` | boolean | — | oui | `true` | `payload.pull_request.merged` | **Non-null uniquement** pour `PullRequestEvent` → cible de la tâche « PR fusionnée vs fermée » |
| `year` | int64 | — | non | `2024` | Année (clé de partition) | Dérivée de `created_at` |
| `month` | int64 | — | non | `1` | Mois (clé de partition) | Dérivée de `created_at` |
| `day` | int64 | — | non | `15` | Jour (clé de partition) | Dérivée de `created_at` |

> Rappel contrat §2 : dans les Parquet bruts partitionnés, `year/month/day` sont
> portés par le **chemin** (`year=2024/month=1/day=15/`) et retirés des fichiers.
> L'échantillon `gh-archive_sample.parquet` les **conserve** en colonnes pour
> une vérification autonome de la forme.

## Notes de volumétrie (cet échantillon de démonstration)
- Lignes ingérées : **5 000** (plafond `--max-events`, extraites du fichier `2024-01-15-15.json.gz`)
- Période couverte : **2024-01-15 15:00:00Z → 15:01:05Z** — le fichier horaire complet contient ~266 000 événements ; on n'écrit que les 5 000 premiers (empreinte committée petite), soit ~65 s de flux.
- Taille : ~150 Ko (Parquet snappy)
- Distribution observée des types (sur ces 5 000) : `PushEvent` 63,7 %, `CreateEvent` 11,6 %, `PullRequestEvent` 6,6 %, `IssueCommentEvent` 4,5 %, `WatchEvent` 3,5 %, … (queue longue de types rares)
- Volume **cible** (échelle M2) : **~107 M événements/mois**, **~14,6 Go compressés/mois**, **~3,1 Md** cumulés — historique complet via BigQuery `githubarchive` (voir `README.md`).

## Conventions
- Horodatages en **UTC** (la source les fournit déjà en `Z`, aucune conversion de fuseau).
- `action` et `pr_merged` sont **structurellement nullables** : leur présence dépend du `type` (hétérogénéité du `payload` — voir `known_issues.md`).
- Pour toute tâche prédictive (croissance des étoiles, fusion de PR…) : **split train/test par `created_at`**, features gelées à l'instant de l'événement (anti-fuite temporelle).
