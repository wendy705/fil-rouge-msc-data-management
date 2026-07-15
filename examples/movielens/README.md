# Référence M1 — Sujet Alt.1 · MovieLens 32M + TMDB

Implémentation de démonstration du sourcing pour une équipe qui vise la
**recommandation** (filtrage collaboratif). Sert d'étalon : elle montre un rendu
M1 **conforme au contrat**, exécutable en direct sur le jeu de démo léger.

## Lancer

```bash
pip install -r ../../requirements.txt
python ingest_movielens.py
```

Aucune clé requise pour la démo (archive publique GroupLens, téléchargée puis
dézippée en mémoire — le zip brut n'est jamais écrit). Produit dans
`sample_output/` : les Parquet partitionnés `year/month`, un échantillon
(`movielens_sample.parquet`), et le `MANIFEST.json`.

## Ce que cette référence démontre (grille M1)

| Critère de la grille M1 | Comment c'est illustré ici |
|---|---|
| Pipeline reproductible | Une commande ; `net.get` gère retries/backoff ; secours synthétique étiqueté si le réseau tombe. |
| Gestion des spécificités de la source | Archive zip multi-CSV → jointure `ratings`×`movies`, epoch → UTC, genres `\|`-séparés conservés. |
| Volumétrie amorcée | ~100 K notes réelles ingérées (démo) ; **cible ~32 M notes** documentée dans le MANIFEST. |
| Sortie documentée | Parquet typé + `data_dictionary.md` + `known_issues.md` + `MANIFEST.json`. |

## Démo vs cible

| | Démo (ce script) | Cible (échelle M2) |
|---|---|---|
| Archive | `ml-latest-small.zip` (~1 Mo) | `ml-32m.zip` (~239 Mo) |
| Notes | ~100 K | ~32 M |
| Reproductibilité | jeu **mis à jour** dans le temps | **release figée** |

Pour viser la cible : `python ingest_movielens.py --variant target` (même code,
même sortie ; à réserver à une machine dimensionnée).

## Le vrai « big data » ici : le coût de calcul, pas le volume

239 Mo tiennent sur un laptop. **Ce n'est pas une contrainte de volume.** La
justification du passage à l'échelle est le **coût de calcul d'un ALS** (filtrage
collaboratif par factorisation matricielle) sur 32 M notes × milliers de films :
mémoire et itérations explosent bien avant la taille des fichiers. On l'assume
honnêtement — voir `known_issues.md` (point 2). C'est ce que M2 doit dimensionner.

## Enrichissement TMDB (chemin présent — non exécuté ici)

`enrich_with_tmdb()` lit `TMDB_API_KEY` depuis l'environnement et interroge l'API
TMDB (une requête par film **distinct**, via `tmdbId` de `links.csv`) pour ajouter
date de sortie, langue, note/popularité TMDB, durée. **Non appelé sans clé** — la
démo tourne donc sans secret. Pour l'activer :

```bash
export TMDB_API_KEY="votre_clé_gratuite"   # Windows : set TMDB_API_KEY=...
python ingest_movielens.py
```

## Le piège à transmettre à M4 (licence)

MovieLens est **strictement non commercial** (recherche/enseignement). Aucun
déploiement public commercial du jeu ni d'un modèle dérivé. Décision à acter avant
toute mise en production — documenté dans `known_issues.md` (point 1).

## Ce que reçoit M2

Le dossier conforme au §7 du contrat : `raw/movielens/year=/month=/…parquet`,
`MANIFEST.json`, `data_dictionary.md`, `known_issues.md`, échantillon versionné.
M2 peut partitionner, nettoyer et passer à l'échelle (32 M notes) sans rouvrir ce
code.
