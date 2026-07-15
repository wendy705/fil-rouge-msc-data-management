# Contrat de sortie M2 → M3  ·  *le relais Big Data → Machine Learning*

> **Deuxième des trois contrats de relais** du fil rouge (M1→M2 : `OUTPUT_CONTRACT.md` · M2→M3 : ce document · M3→M4 : `CONTRACT_M3_to_M4.md`).
>
> **À quoi sert ce document.** Il définit **ce que chaque équipe produit à la fin de M2 (Big Data & Cloud)** — donc **ce que le module M3 (Introduction au ML) peut supposer en entrée.** Tant que ce contrat est respecté, l'intervenant M3 peut concevoir sa séance sans rouvrir le code de nettoyage, et le piège n°1 de M3 (la **fuite temporelle**) est déjà désamorcé en amont.
>
> **Règle d'or :** M3 ne doit jamais avoir à se demander « cette colonne est-elle disponible au moment de la prédiction ? ». Le schéma des features répond à la question, colonne par colonne.

---

## 1. Ce que M2 reçoit, ce que M2 produit

- **Entrée (de M1) :** `data/raw/<source>/` partitionné + `MANIFEST.json` + dictionnaire + known_issues (contrat M1→M2, §7).
- **Sortie (vers M3) :** un **jeu prêt pour le ML** — une table d'exemples nettoyée, typée, sans fuite, avec un schéma de features documenté, une **politique de découpe** train/test explicite, et la distribution de la cible.

---

## 2. Arborescence de sortie (obligatoire, identique pour tous les sujets)

```
<repo-equipe>/
├── processing/
│   └── build_features_<source>.py   # nettoyage + features, ré-exécutable en 1 commande
├── data/
│   ├── clean/<source>/              # jeu propre à l'échelle (Parquet partitionné)
│   └── features/<source>/           # TABLE ML : 1 ligne = 1 exemple, features + cible
├── docs/
│   ├── feature_schema.md            # 1 ligne par feature (voir §4) — colonne anti-fuite OBLIGATOIRE
│   ├── split_policy.md              # comment on découpe train/val/test (voir §5)
│   └── known_issues.md              # repris de M1 + nettoyage effectué + limites restantes
├── DATASET_CARD.json               # carte d'identité du jeu ML (voir §3)
└── README.md
```

- `data/clean/` et `data/features/` sont **git-ignorés** (volumineux). On versionne le **code**, les **docs**, la **DATASET_CARD** et un **échantillon** de la table de features (`data/sample/features_<source>.parquet`, ≤ 1 000 lignes).
- La **cible** (`target`) est une colonne nommée et documentée. Une seule.

---

## 3. `DATASET_CARD.json` (la carte d'identité du jeu ML)

Produite automatiquement par le pipeline de features. Schéma minimal :

```json
{
  "source": "hacker-news",
  "subject_code": "C",
  "built_at_utc": "2026-11-10T09:20:00Z",
  "upstream_manifest": "MANIFEST.json@a1b2c3d",
  "task_type": "classification",
  "target": "is_front_page",
  "target_distribution": { "0": 0.94, "1": 0.06 },
  "n_examples": 1180000,
  "n_features": 11,
  "feature_list": ["title_len", "hour_of_day", "day_of_week", "author_karma_bucket", "..."],
  "split_policy": "temporal",
  "split_counts": { "train": 900000, "val": 140000, "test": 140000 },
  "leakage_checked": true,
  "missing_value_policy": "median-impute numeric, 'unknown' category",
  "volume_note": "features à l'échelle mois complet ; cible = passage en front page"
}
```

> **Pour M3 :** `task_type`, `target`, `target_distribution` (→ choix des métriques : AUC/F1 si déséquilibré, pas l'exactitude), `split_policy` et `split_counts` suffisent à cadrer l'entraînement sans lire le code.

---

## 4. Schéma des features (`docs/feature_schema.md`) — *le cœur du contrat*

Une ligne **par feature** + la cible. La colonne **« Disponible à l'instant de prédiction ? »** est **obligatoire** : c'est le garde-fou anti-fuite.

| Feature | Type | Description | Dérivée de | **Dispo à l'instant de prédiction ?** | Cible ? |
|---|---|---|---|:--:|:--:|
| `title_len` | int | Longueur du titre | `title` | ✅ oui | non |
| `hour_of_day` | int | Heure de publication (UTC) | `time_unix` | ✅ oui | non |
| `score` | int | Score cumulé | `score` | ❌ **NON (fuite)** | *(cible dérivée)* |
| `is_front_page` | bool | Passé en une | seuil sur `score` | — | ✅ **cible** |

> **Règle :** toute feature marquée ❌ est **interdite en entrée du modèle**. Si une colonne n'est connue qu'*après* l'événement à prédire, elle ne peut être qu'une **cible**, jamais une feature.

---

## 5. Politique de découpe (`docs/split_policy.md`)

Explicite et **justifiée par sujet** — car un mauvais découpage invalide toute l'évaluation de M3 :

| Sujet | Découpe imposée | Pourquoi |
|---|---|---|
| C · Hacker News | **temporelle** (par `time_unix`) | Le score s'accumule → un split aléatoire fuiterait le futur. |
| E · GDELT | **temporelle** (par `DATEADDED`) | Prévision → on ne s'entraîne jamais sur des dates postérieures au test. |
| D · GH Archive (étoiles) | **temporelle** | Idem : compter des étoiles futures = fuite. |
| A · NYC taxis | temporelle (par mois) recommandée | Éviter d'apprendre un mois et tester le même. |
| B · OpenAQ | **temporelle par station** | Prévision de série ; pas de mélange passé/futur d'une même station. |
| Alt.1 · MovieLens | par utilisateur / temporelle (leave-last-out) | Protocole reco standard. |
| Alt.2 · Amazon | temporelle | `helpful_vote` s'accumule → cible, pas feature. |

---

## 6. Reproductibilité

Depuis la sortie M1, une commande produit le jeu ML :

```bash
python processing/build_features_<source>.py --config config/sources.yml
```

Critère : sur un clone neuf disposant de la sortie M1, la commande reproduit une table de features conforme à la `DATASET_CARD.json`.

---

## 7. Checklist de relais — *ce que M3 peut supposer acquis*

- [ ] Table de features dans `data/features/<source>/`, 1 ligne = 1 exemple, typée.
- [ ] Une colonne **cible** nommée et documentée ; `task_type` renseigné.
- [ ] `docs/feature_schema.md` avec la colonne **anti-fuite** remplie pour chaque feature.
- [ ] `docs/split_policy.md` : découpe explicite et justifiée (temporelle là où c'est requis).
- [ ] `DATASET_CARD.json` valide, dont `target_distribution` (pour le choix des métriques).
- [ ] Échantillon versionné de la table de features.

**Si un item manque, le jalon M2 n'est pas validé** — parce que M3 ne peut pas entraîner un modèle honnête dessus.

---

*Contrat de relais Big Data → ML. Le patron est `OUTPUT_CONTRACT.md` (M1→M2) ; la suite est `CONTRACT_M3_to_M4.md`.*
