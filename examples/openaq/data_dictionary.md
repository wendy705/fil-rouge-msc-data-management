# Dictionnaire de données — `openaq`

**Source :** OpenAQ API REST v3 · **Code sujet :** B · **Format :** Parquet · **Partition :** `country/date`

> ⚠ **L'échantillon versionné (`sample_output/`) est SYNTHÉTIQUE** — structure/types
> uniquement, **pas des mesures réelles**. Il sert à valider la FORME attendue par
> M2. Le schéma ci-dessous est celui de la sortie réelle de l'API v3.

| Champ | Type | Unité | Nullable | Exemple | Description | Particularité / piège source |
|---|---|---|---|---|---|---|
| `location_id` | int64 | — | non | `2001` | Identifiant de la station OpenAQ | Stable ; sert de clé pour le chemin S3 bulk (`locationid=`) |
| `sensor_id` | int64 | — | non | `20011` | Identifiant du capteur (1 capteur = 1 polluant) | Une station porte plusieurs capteurs (`/v3/sensors/{id}/measurements`) |
| `parameter` | string | — | non | `pm25` | Polluant mesuré | Vocabulaire hétérogène : `pm25`, `no2`, `o3`, `pm10`, `so2`, `co`… |
| `value` | float64 | voir `unit` | oui | `12.8` | Valeur de la mesure | Peut être nulle/négative selon le capteur → à nettoyer (M2) |
| `unit` | string | — | non | `µg/m³` | Unité de `value` | ⚠ **Hétérogène** : `µg/m³` mais aussi `ppm`/`ppb` → normaliser avant tout ML |
| `datetime_utc` | timestamp (UTC) | — | non | `2026-09-13T00:00:00Z` | Horodatage de la mesure en UTC | ⚠ Toujours lire le champ **UTC** de l'API (jamais l'heure locale) |
| `latitude` | float64 | degrés | oui | `48.8566` | Latitude de la station (WGS84) | Null si station mobile / non géolocalisée |
| `longitude` | float64 | degrés | oui | `2.3522` | Longitude de la station (WGS84) | Idem |
| `country_iso` | string | — | non | `FR` | Code pays ISO-3166 alpha-2 | Sert de clé de partition (`country`) |
| `provider` | string | — | oui | `Airparif` | Fournisseur des données | ⚠ **Porteur de la LICENCE** — attribution obligatoire (app publique) |
| `country` | string | — | non | `FR` | **Clé de partition** = `country_iso` | Encodée dans le chemin (`country=FR/`), retirée des fichiers |
| `date` | string (YYYY-MM-DD) | — | non | `2026-09-13` | **Clé de partition** = jour UTC de `datetime_utc` | Encodée dans le chemin (`date=2026-09-13/`) |

## Notes de volumétrie (cet échantillon de démonstration)
- Lignes générées : **500** (SYNTHÉTIQUES — 3 pays × 3 polluants × ~55 h)
- Pays : **FR, IT, DE** · Polluants : **pm25, no2, o3** · Unité : **µg/m³**
- Période couverte : **2026-09-13 → 2026-09-15** · Taille : ~60 Ko
- Volume **cible** (échelle M2) : **2+ milliards de mesures, 141 pays** →
  dizaines à centaines de Go, à extraire via l'**archive S3 publique** (pas l'API).

## Conventions
- Horodatages en **UTC** (colonne `datetime_utc` en type timestamp, pas en texte).
- Partition **`country/date`** : une station-jour = un sous-dossier ; ré-exécution
  idempotente (remplace la partition, pas d'append en double).
- Tâche ML visée : **prévision** de concentration (PM2.5/NO2/O3) à N heures ;
  **classification** de dépassement de seuil OMS. Voir `known_issues.md` pour le
  nettoyage requis (unités, lacunes, fuseaux, licences).
