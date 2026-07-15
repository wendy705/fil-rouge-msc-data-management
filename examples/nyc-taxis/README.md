# Référence M1 — Sujet A · Trajets de taxis NYC (TLC)

Implémentation de démonstration du sourcing pour le corpus **NYC TLC Trip
Records**. Sert d'étalon : elle montre un rendu M1 **conforme au contrat**,
exécutable en direct sur des données réelles, sans clé ni authentification.

## Lancer

```bash
pip install -r ../../requirements.txt
python ingest_nyc_taxis.py --taxi-type yellow --year 2024 --month 1 --limit 5000
```

Aucune clé requise : les fichiers Parquet mensuels de la TLC sont servis via
CloudFront à des **URL prévisibles** (`https://d37ci6vzurychx.cloudfront.net/
trip-data/yellow_tripdata_YYYY-MM.parquet`). Le script télécharge le mois demandé
dans un **cache local** (`--cache-dir`, hors du dépôt, git-ignoré), en lit une
**tranche de démonstration** et produit dans `sample_output/` : les Parquet
partitionnés `year/month`, un échantillon (`nyc-taxis_sample.parquet`) et le
`MANIFEST.json`.

> **Empreinte committée volontairement petite (~0,3 Mo).** Le fichier mensuel
> complet (~50 Mo, ~3 M lignes) **n'est pas committé** : c'est le rôle de
> `data/raw/` (git-ignoré). Seules les 5 000 premières lignes sont versionnées
> pour vérifier la forme.

## État d'exécution

**Exécuté ici sur données RÉELLES** : `yellow_tripdata_2024-01.parquet`
(2 964 624 lignes, 49,96 Mo). Tranche committée = **5 000 lignes**
(échantillon = 1 000). Le script prévoit un **repli synthétique** clairement
étiqueté (MANIFEST `notes` = « DONNÉES SYNTHÉTIQUES ») si le téléchargement
échoue, pour que le dossier reste complet et vérifiable hors ligne.

## Ce que cette référence démontre (grille M1)

| Critère de la grille M1 | Comment c'est illustré ici |
|---|---|
| Pipeline reproductible | Une commande, aucun secret ; `net.get` gère retries/backoff ; `--extracted-at` figé → MANIFEST reproductible. |
| Gestion des spécificités de la source | Fuseau **local NY → UTC**, partition dérivée de l'heure locale, `duration_min` dérivée, effet de bord de mois assumé. |
| Volumétrie amorcée | Tranche réelle ingérée ; volume cible ~3 Md de trajets documenté dans le MANIFEST. |
| Sortie documentée | Parquet typé + `data_dictionary.md` + `known_issues.md` + `MANIFEST.json`. |

## Sortie produite (conforme au §2 du contrat)

```
sample_output/
├── raw/nyc-taxis/
│   ├── year=2024/month=1/part-00000.parquet   (4 991 lignes)
│   └── year=2023/month=12/part-00000.parquet  (9 lignes — effet de bord de mois)
├── nyc-taxis_sample.parquet                    (1 000 lignes)
└── MANIFEST.json
```

## Passer à l'échelle (volume cible, échelle M2)

- **Historique complet** : ~3 milliards de trajets depuis 2009, un fichier
  Parquet par mois × (`yellow`, `green`, `fhvhv`). Multi-Go → Spark/cloud
  justifié. On itère la même fonction `download_month` sur la plage de mois.
- **Discipline de coût** : ne lire que les colonnes utiles (projection Parquet),
  partitionner par `year/month`, borner les plages de dates.
- **Complément API** : NYC Open Data (Socrata) expose des vues REST des mêmes
  jeux — utile pour des extraits filtrés, mais le Parquet CloudFront reste la
  voie de masse.

## L'angle à transmettre (éviter le rendu « tutoriel »)

Le dataset est ultra-connu : la valeur vient d'une **fusion externe**. Pistes :
météo (NOAA), calendrier d'événements/jours fériés, et surtout le **congestion
pricing de Manhattan (2025)** comme rupture exploitable (avant/après). Tâches ML
proposées : régression durée/tarif, prévision de la demande par **zone/heure**
(heure **locale** NY), classification du pourboire (conditionnée au paiement
carte — voir `known_issues.md`).

## Ce que reçoit M2

Le dossier conforme au §7 du contrat : `raw/nyc-taxis/year=/month=/…parquet`,
`MANIFEST.json`, `data_dictionary.md`, `known_issues.md`, échantillon versionné.
M2 peut partitionner, nettoyer et passer à l'échelle sans rouvrir ce code.

## Licence

Données publiques **NYC Open Data / TLC** — usage libre.
