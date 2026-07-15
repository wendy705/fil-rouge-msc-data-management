# Dictionnaire de données — `nyc-taxis`

**Source :** NYC TLC Trip Records (Parquet CloudFront) · **Code sujet :** A · **Format :** Parquet · **Partition :** `year/month`

| Champ | Type | Unité | Nullable | Exemple | Description | Particularité / piège source |
|---|---|---|---|---|---|---|
| `pickup_datetime_utc` | timestamp (UTC) | — | oui | `2024-01-01T05:57:55Z` | Heure de prise en charge, convertie en UTC | ⚠ Source en **heure locale NY** ; `NaT` autour des transitions d'heure d'été (voir `known_issues.md`) |
| `dropoff_datetime_utc` | timestamp (UTC) | — | oui | `2024-01-01T06:17:43Z` | Heure de dépose, convertie en UTC | Idem convention locale → UTC |
| `passenger_count` | Int64 | passagers | oui | `1` | Nb de passagers **saisi par le chauffeur** | Souvent `0` ou `null` (non fiable) — voir `known_issues.md` |
| `trip_distance` | float64 | miles | non | `1.72` | Distance parcourue (compteur) | En **miles**, pas en km ; `0.0` fréquent (compteur non enclenché) |
| `PULocationID` | Int64 | id zone | non | `186` | Zone TLC de prise en charge | 1–265, réfère au shapefile *Taxi Zone* — **pas** de GPS |
| `DOLocationID` | Int64 | id zone | non | `79` | Zone TLC de dépose | Idem ; `264`/`265` = zones « Unknown/N.A. » |
| `fare_amount` | float64 | USD | non | `17.70` | Tarif au compteur (hors extras) | Valeurs **négatives** possibles (annulations/litiges) |
| `tip_amount` | float64 | USD | non | `0.00` | Pourboire | **Cartes uniquement** — pourboires espèces non enregistrés (biais) |
| `total_amount` | float64 | USD | non | `22.70` | Montant total facturé | = tarif + taxes + surcharges + pourboire |
| `duration_min` | float64 | minutes | non | `19.8` | Durée = dropoff − pickup (horloge locale) | **Dérivée** ; valeurs `<= 0` et aberrantes (> 24 h) présentes |
| `year` | Int64 | — | non | `2024` | Année (clé de partition) | **Dérivée de l'heure LOCALE de pickup** (colle au fichier mensuel TLC) |
| `month` | Int64 | — | non | `1` | Mois (clé de partition) | Idem ; les trajets de fin de mois créent une partition voisine (ex. `2023/12`) |

## Notes de volumétrie (cet échantillon de démonstration)
- Lignes ingérées (tranche committée) : **5 000** (les 5 000 premières lignes de `yellow_tripdata_2024-01.parquet`)
- Partitions produites : `year=2024/month=1` (4 991 lignes) + `year=2023/month=12` (9 lignes, effet de bord de mois)
- Période **locale** couverte par la tranche : **2023-12-31 23:39 → 2024-01-01 01:02** (les 5 000 premiers trajets tiennent dans ~1 h 20)
- Taille committée : ~0,3 Mo (2 fichiers Parquet + échantillon + MANIFEST)
- Fichier mensuel **complet** (non committé) : ~2,96 M lignes, ~50 Mo
- Volume **cible** (échelle M2) : **~3 milliards de trajets depuis 2009**, multi-Go → Spark/cloud

## Conventions
- Horodatages en **UTC** (contrat §2). Les valeurs brutes TLC sont en **heure locale de New York** (`America/New_York`), localisées puis converties.
- Les clés de partition `year`/`month` sont dérivées de l'heure **locale** de pickup, pas de l'UTC : c'est ce qui aligne la partition sur le découpage mensuel des fichiers TLC.
- Pour une feature « heure de la journée » (prévision de la demande), reconvertir `pickup_datetime_utc` vers `America/New_York` : l'heure locale, pas l'heure UTC, porte le signal (pointes du matin/soir NY).
- Distances en **miles**, montants en **USD** — à documenter avant toute fusion externe.
