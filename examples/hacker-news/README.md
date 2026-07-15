# Référence M1 — Sujet C · Hacker News

Implémentation de démonstration du sourcing pour le corpus Hacker News. Sert
d'étalon : elle montre un rendu M1 **conforme au contrat**, exécutable en direct.

## Lancer

```bash
pip install -r ../../requirements.txt
python ingest_hn.py --limit 60
```

Aucune clé requise (API Firebase, MIT, sans limite de débit). Produit dans
`sample_output/` : les Parquet partitionnés `year/month`, un échantillon, et le
`MANIFEST.json`.

## Ce que cette référence démontre (grille M1)

| Critère de la grille M1 | Comment c'est illustré ici |
|---|---|
| Pipeline reproductible | Une commande, aucune dépendance à un secret ; `net.get_json` gère retries/backoff. |
| Gestion des spécificités de la source | Pas d'endpoint batch → flux récent via API, **historique via BigQuery** (voir ci-dessous). |
| Volumétrie amorcée | Échantillon réel ingéré ; volume cible ~48 M documenté dans le MANIFEST. |
| Sortie documentée | Parquet typé + `data_dictionary.md` + `MANIFEST.json`. |

## Amorçage de l'historique complet (~48 M items)

L'API ne sert pas de gros batch historique. Pour l'historique, requête BigQuery
**partitionnée** (discipline coût — jamais `SELECT *`) :

```sql
SELECT id, `by`, time, title, url, score, descendants
FROM `bigquery-public-data.hacker_news.full`
WHERE type = 'story'
  AND time_ts >= TIMESTAMP('2024-01-01')   -- borne = coût maîtrisé
```

Puis on ne streame que le nouveau via l'API (id > dernier vu).

## Le piège à transmettre à M3 (fuite temporelle)

`score` et `descendants` s'**accumulent après publication**. Les utiliser comme
features = fuite du futur. Règle : **split train/test par `time_unix`**, features
gelées à l'instant de publication (titre, heure, auteur). Documenté dans
`data_dictionary.md` et `known_issues.md`.

## Ce que reçoit M2

Le dossier conforme au §7 du contrat : `data/raw/hacker-news/year=/month=/…parquet`,
`MANIFEST.json`, `data_dictionary.md`, échantillon versionné. M2 peut partitionner,
nettoyer et passer à l'échelle sans rouvrir ce code.
