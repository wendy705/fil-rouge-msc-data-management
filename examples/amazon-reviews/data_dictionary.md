# Dictionnaire de données — `amazon-reviews`

**Source :** Amazon Reviews 2023 (UCSD / McAuley lab) · **Code sujet :** Alt.2 · **Format :** Parquet · **Partition :** `year/month`

| Champ | Type | Unité | Nullable | Exemple | Description | Particularité / piège source |
|---|---|---|---|---|---|---|
| `rating` | Float64 | étoiles (1–5) | non | `5.0` | Note attribuée par l'auteur de l'avis | **LABEL de sentiment.** Distribution très déséquilibrée (5★ dominants) |
| `title` | string | — | oui | `Such a lovely scent but not overpowering.` | Titre de l'avis | Texte libre, majoritairement anglophone |
| `text` | string | — | oui | `This spray is really nice…` | Corps de l'avis | **Feature NLP principale** ; peut être vide/court |
| `asin` | string | — | non | `B00YQ6X8EO` | Identifiant produit **variante** | Variante précise (couleur, taille, format) |
| `parent_asin` | string | — | non | `B097R46CSY` | Identifiant produit **parent** | ⚠ **Agréger la reco au niveau `parent_asin`**, pas `asin` |
| `user_id` | string | — | non | `AGKHLEW2SOWHNMFQIJGBECAF7INQ` | Identifiant utilisateur (hashé) | Clé du filtrage collaboratif (reco) |
| `timestamp` | Int64 | **ms** (epoch UTC) | non | `1588687728923` | Date de l'avis en **millisecondes** epoch | ⚠ **/1000 avant conversion**, sinon on tombe en l'an ~52000 |
| `datetime_utc` | timestamp (UTC) | — | non | `2020-05-05T14:08:48Z` | `timestamp` converti en UTC | **Seule date de référence pour le split temporel** |
| `helpful_vote` | Int64 | votes | oui | `430` | Nb de votes « utile » **observé à l'extraction** | ⚠ **CIBLE, pas feature** — s'accumule après publication (fuite temporelle) |
| `verified_purchase` | boolean | — | oui | `true` | Achat vérifié par Amazon | Biais : avis non vérifiés (promo/faux) surreprésentés dans certaines catégories |
| `year` | Int64 | — | non | `2020` | Année (clé de partition) | Dérivée de `timestamp` |
| `month` | Int64 | — | non | `5` | Mois (clé de partition) | Dérivée de `timestamp` |

> Champ source ignoré à l'ingestion : `images` (URL d'images jointes), non pertinent pour sentiment/reco.

## Notes de volumétrie (cet échantillon de démonstration)
- Lignes ingérées : **2 000** (début du flux streamé de la catégorie `All_Beauty`)
- Période couverte : **2004-08-15 → 2023-03-11**
- Taille : ~1,9 Mo (Parquet partitionné) — **140 fichiers** de partition (avertissement « petits fichiers », voir `known_issues.md`)
- Volume **cible** (échelle M2) : **~571 M d'avis** toutes catégories, en téléchargement direct des `.jsonl.gz` par catégorie

## Conventions
- Horodatages en **UTC**. `timestamp` est en **millisecondes** — piège d'unité documenté ci-dessus.
- `rating` est le **label** de sentiment ; `title` + `text` sont les **features** d'entrée.
- `helpful_vote` est une **cible** potentielle (il s'accumule) : toute analyse prédictive doit figer les features à l'instant `datetime_utc` (anti-fuite temporelle — voir `known_issues.md`).
- Reco : agréger au niveau `parent_asin` (produit), pas `asin` (variante).
