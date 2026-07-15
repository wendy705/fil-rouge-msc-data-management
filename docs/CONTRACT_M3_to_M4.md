# Contrat de sortie M3 → M4  ·  *le relais Machine Learning → Intégration*

> **Troisième des trois contrats de relais** du fil rouge (M1→M2 : `OUTPUT_CONTRACT.md` · M2→M3 : `CONTRACT_M2_to_M3.md` · M3→M4 : ce document).
>
> **À quoi sert ce document.** Il définit **ce que chaque équipe produit à la fin de M3 (Introduction au ML)** — donc **ce que le module M4 (Project Sprint) peut supposer en entrée.** Tant que ce contrat est respecté, l'équipe M4 construit son produit (carte, tableau de bord, tracker) **par-dessus une interface d'inférence stable**, sans jamais ré-entraîner ni rouvrir le code d'entraînement.
>
> **Règle d'or :** M4 appelle **une seule fonction** — `predict(entrée) → prédiction` — et n'a besoin de rien d'autre pour brancher son interface.

---

## 1. Ce que M3 reçoit, ce que M3 produit

- **Entrée (de M2) :** table de features + schéma + politique de découpe + `DATASET_CARD.json` (contrat M2→M3, §7).
- **Sortie (vers M4) :** un **modèle entraîné**, un **rapport d'évaluation** honnête, et surtout une **interface d'inférence** : le point de contact unique du produit final.

---

## 2. Arborescence de sortie (obligatoire, identique pour tous les sujets)

```
<repo-equipe>/
├── model/
│   └── model_<source>.<ext>         # artefact sérialisé + version (git-ignoré si lourd, sinon versionné)
├── inference/
│   ├── predict.py                   # expose predict(features: dict) -> dict  (LE point de contact M4)
│   ├── input_schema.json            # contrat d'ENTRÉE : champs attendus + types
│   └── output_schema.json           # contrat de SORTIE : forme de la prédiction
├── docs/
│   └── eval_report.md               # métriques + baseline + limites honnêtes (voir §5)
├── MODEL_CARD.json                  # carte d'identité du modèle (voir §3)
├── requirements.txt                 # dépendances d'inférence (runtime, pas d'entraînement)
└── README.md
```

- L'artefact modèle peut être versionné s'il est léger, sinon git-ignoré + instructions de régénération. **`predict.py` et les deux schémas sont toujours versionnés** : c'est le contrat.
- `predict.py` **charge le modèle une seule fois** et expose une fonction pure ; il **ne ré-entraîne jamais**.

---

## 3. `MODEL_CARD.json` (la carte d'identité du modèle)

```json
{
  "source": "hacker-news",
  "subject_code": "C",
  "trained_at_utc": "2026-12-05T16:40:00Z",
  "upstream_dataset_card": "DATASET_CARD.json@e4f5g6h",
  "task_type": "classification",
  "target": "is_front_page",
  "model_family": "gradient_boosting",
  "metrics": { "roc_auc": 0.78, "f1": 0.41, "precision": 0.39, "recall": 0.44 },
  "baseline": { "name": "classe majoritaire", "roc_auc": 0.50 },
  "required_features": ["title_len", "hour_of_day", "day_of_week", "..."],
  "intended_use": "estimer la probabilité qu'un post passe en une, à l'instant de sa publication",
  "known_limits": "corpus anglophone communautaire ; ne prédit pas le contenu viral hors HN",
  "not_for": "décision automatique sans humain ; généralisation hors HN"
}
```

> **Pour M4 :** `required_features` (ce que l'interface doit fournir), `metrics` vs `baseline` (à afficher honnêtement dans la démo), `intended_use` / `not_for` (le cadrage à respecter — crucial pour **GDELT** : « signal de couverture médiatique », **pas** vérité terrain).

---

## 4. L'interface d'inférence (`inference/predict.py`) — *le cœur du contrat*

Signature **stable et unique** que M4 peut appeler :

```python
def predict(features: dict) -> dict:
    """Prend un dict conforme à input_schema.json, renvoie un dict conforme à
    output_schema.json. Charge le modèle une fois (au niveau module), valide
    l'entrée, ne ré-entraîne jamais, est déterministe."""
    ...
    return {"prediction": ..., "score": ..., "model_version": "..."}
```

- **Contrat d'entrée** (`input_schema.json`) : les champs **exactement** attendus, leurs types, leurs bornes. M4 sait quoi fournir sans deviner.
- **Contrat de sortie** (`output_schema.json`) : forme de la prédiction (classe/probabilité/valeur), unités, plage. M4 sait quoi afficher.
- **Ne demande que des features disponibles à l'instant de prédiction** (cohérence avec la colonne anti-fuite du contrat M2→M3).
- Optionnel mais recommandé : un mince point d'entrée HTTP (`inference/serve.py`, FastAPI) qui n'est qu'un emballage autour de `predict()`.

---

## 5. Rapport d'évaluation (`docs/eval_report.md`)

Honnête, pas promotionnel :
- **Métrique(s) justifiée(s)** par la nature de la tâche et la distribution de la cible (pas d'exactitude brute sur un jeu déséquilibré).
- **Comparaison à une baseline** explicite (classe majoritaire, persistance, popularité…). Un modèle qui ne bat pas sa baseline est un résultat, pas un échec à cacher.
- **Protocole** : rappel de la découpe (temporelle là où requis), pas de fuite.
- **Limites lucides** : là où le modèle se trompe, et pourquoi. Cadrage par sujet (GDELT = signal, pas vérité terrain).

---

## 6. Checklist de relais — *ce que M4 peut supposer acquis*

- [ ] `inference/predict.py` expose `predict(features) -> dict`, charge le modèle une fois, ne ré-entraîne pas.
- [ ] `input_schema.json` + `output_schema.json` présents et cohérents avec `predict`.
- [ ] Artefact modèle disponible (versionné ou régénérable en une commande).
- [ ] `MODEL_CARD.json` valide (métriques, baseline, `required_features`, `intended_use`/`not_for`).
- [ ] `docs/eval_report.md` : métrique justifiée + baseline + limites.
- [ ] `requirements.txt` d'inférence (runtime) fonctionnel sur clone neuf.

**Si un item manque, le jalon M3 n'est pas validé** — parce que M4 ne peut pas construire un produit dessus.

---

## 7. Et M4 ?

M4 n'a pas de « contrat de sortie » vers un module aval : sa sortie est le **produit de bout en bout + la soutenance au Demo Day**. Son entrée est ce contrat. Le produit se construit **par-dessus `predict()`** : carte choroplèthe, tableau de bord temps réel, tracker de tendances — selon le livrable du sujet.

---

*Contrat de relais ML → Intégration. Il clôt la chaîne : `OUTPUT_CONTRACT.md` (M1→M2) → `CONTRACT_M2_to_M3.md` → ce document → Demo Day.*
