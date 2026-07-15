# Projet fil rouge — dépôt de démarrage (étape M1 · Sourcing)

MSc Data Management 2026-2027. Ce dépôt est le **point de départ commun** de toutes
les équipes pour l'étape **M1 (Sourcing)** — et le socle sur lequel s'enchaînent
M2 (Big Data), M3 (ML) et M4 (Intégration).

## Ce que contient ce dépôt

| Élément | Rôle |
|---|---|
| `docs/OUTPUT_CONTRACT.md` | **Le contrat de sortie M1 → M2.** À lire en premier : c'est ce que vous devez produire. |
| `docs/CONTRACT_M2_to_M3.md` | Contrat M2 → M3 (Big Data → ML) : jeu de features sans fuite + politique de découpe. |
| `docs/CONTRACT_M3_to_M4.md` | Contrat M3 → M4 (ML → Intégration) : interface d'inférence `predict()` stable. |
| `docs/data_dictionary_TEMPLATE.md` | Gabarit du dictionnaire de données à livrer. |
| `src/filrouge/` | Petite bibliothèque partagée (HTTP robuste, écriture Parquet partitionnée, MANIFEST). Elle standardise la **sortie**, pas le sourcing. |
| `ingest_template.py` | Le gabarit à copier pour écrire votre pipeline. |
| `config/sources.example.yml` | Modèle de configuration (sans secret). |
| `examples/<source>/` | **Une référence complète par jeu de données** (code + dictionnaire + échantillon). Le « à quoi doit ressembler un bon rendu ». |
| `DATA_LICENSES.md` | Licences & attributions des échantillons de données (citations MovieLens & Amazon obligatoires). |

## Démarrage rapide

```bash
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt

# 1. Lire le contrat
#    docs/OUTPUT_CONTRACT.md

# 2. S'inspirer de la référence de votre sujet
#    examples/hacker-news/ , examples/nyc-taxis/ , ...

# 3. Copier le gabarit et écrire votre pipeline
cp ingest_template.py ingestion/ingest_<source>.py
cp config/sources.example.yml config/sources.yml

# 4. Lancer
python ingestion/ingest_<source>.py --config config/sources.yml
```

À la fin de M1, votre dépôt doit satisfaire **toute la checklist du §7 du contrat**.
Si un item manque, M2 ne peut pas démarrer sur votre travail — donc le jalon n'est
pas validé.

## Les 7 sujets (voir la fiche « Jeux de données » pour le détail)

| Code | Sujet | Référence |
|---|---|---|
| A | Trajets de taxis NYC (TLC) | `examples/nyc-taxis/` |
| B | OpenAQ — qualité de l'air | `examples/openaq/` |
| C | Hacker News — corpus complet | `examples/hacker-news/` |
| D | GH Archive — activité GitHub | `examples/gh-archive/` |
| E | GDELT 2.0 — événements mondiaux | `examples/gdelt/` |
| Alt.1 | MovieLens 32M + TMDB | `examples/movielens/` |
| Alt.2 | Amazon Reviews 2023 | `examples/amazon-reviews/` |

## Note pour l'équipe pédagogique

Les références de `examples/` sont des **implémentations de démonstration** : elles
prouvent que le livrable est atteignable, servent d'étalon de correction, et
produisent l'échantillon propre qui permet à l'intervenant M2 de démarrer sans
attendre les rendus étudiants. **À doser côté étudiants** : distribuer le squelette
et le contrat, garder la référence complète du sujet choisi comme corrigé.
