# Référence M1 — Alt.2 · Amazon Reviews 2023

Implémentation de démonstration du sourcing pour le corpus **Amazon Reviews 2023**
(UCSD / McAuley lab · niveau **AVANCÉ** · NLP + recommandation à grande échelle).
Sert d'étalon : elle montre un rendu M1 **conforme au contrat**, exécutable en
direct, sur une source **massive** (571 M d'avis) distribuée en fichiers `.gz`.

## Lancer

```bash
pip install -r ../../requirements.txt
python ingest_amazon_reviews.py --category All_Beauty --limit 2000
```

Aucune clé requise. Le pipeline **streame** le début du fichier
`All_Beauty.jsonl.gz` (décompression gzip incrémentale) et **s'arrête après
`--limit` avis** : il ne télécharge donc pas les ~94 Mo de la catégorie. Produit
dans `sample_output/` : les Parquet partitionnés `year/month`, un échantillon
(`amazon-reviews_sample.parquet`), et le `MANIFEST.json`.

## Ce que cette référence démontre (grille M1)

| Critère de la grille M1 | Comment c'est illustré ici |
|---|---|
| Pipeline reproductible | Une commande, aucune clé ; streaming gzip **incrémental**, pas de téléchargement complet. |
| Gestion des spécificités de la source | **Pas d'API temps réel** → streaming direct du `.jsonl.gz` ; loader HuggingFace cassé **contourné** ; `timestamp` en **millisecondes** correctement converti. |
| Volumétrie amorcée | 2 000 avis **réels** streamés ; volume cible **571 M** documenté dans le MANIFEST. |
| Sortie documentée | Parquet typé partitionné `year/month` + `data_dictionary.md` + `MANIFEST.json`. |

## Amorçage du volume complet (~571 M avis)

La source **n'est pas une API** : chaque catégorie est un fichier `.jsonl.gz` en
téléchargement direct. Pour ingérer une catégorie entière :

```bash
# Téléchargement direct d'une catégorie (base URL McAuley lab) :
curl -O https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/review_categories/Books.jsonl.gz
```

⚠ **Le chargeur HuggingFace `datasets` est cassé sur les versions récentes.** Si
vous tenez à passer par HuggingFace plutôt que par le DL direct, **épinglez la
version** :

```python
# pip install "datasets==2.17"
# from datasets import load_dataset
# ds = load_dataset("McAuley-Lab/Amazon-Reviews-2023",
#                   "raw_review_All_Beauty", trust_remote_code=True)
```

En production on privilégie le **téléchargement/streaming direct** (ce que fait
ce pipeline) : plus stable, pas de dépendance au loader.

## Les pièges à transmettre (M3)

- **Unité de temps.** `timestamp` = **millisecondes** epoch → diviser par 1000
  avant conversion. Sinon dates aberrantes et partitionnement corrompu.
- **Fuite temporelle.** `helpful_vote` **s'accumule après publication** → c'est
  une **cible**, pas une feature. Split train/test **par `datetime_utc`**, le
  label de sentiment étant `rating`.
- **Recommandation.** Agréger au niveau `parent_asin` (produit), pas `asin`
  (variante).

## Licence — à retenir pour M4

Le **packaging** du dataset (McAuley Lab) est sous **licence MIT**, mais le
**texte des avis** reste régi par les **Amazon Customer Reviews Terms of Use** :
toute redistribution du texte suppose d'accepter la politique d'Amazon.
**Citation obligatoire** : Hou et al., *« Bridging Language and Items for
Retrieval and Recommendation »*, ACL 2024. À anticiper avant toute mise à
disposition en M4 (pas d'usage contraire aux ToU d'Amazon).
*(La mention « CC BY-SA » qui circulait dans les documents était erronée.)*

## Ce que reçoit M2

Le dossier conforme au §7 du contrat : `sample_output/raw/amazon-reviews/year=/month=/…parquet`,
`MANIFEST.json`, `data_dictionary.md`, échantillon versionné. M2 peut compacter
les partitions, nettoyer et passer à l'échelle (571 M) sans rouvrir ce code.
