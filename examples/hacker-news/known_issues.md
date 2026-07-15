# known_issues — hacker-news (ce que l'aval doit gérer)

1. **Fuite temporelle (majeur).** `score` et `descendants` s'accumulent après
   publication → ce sont des **cibles**, pas des features. M3 : split train/test
   **par date** (`time_unix`), features gelées à l'instant de publication.
2. **Pas d'endpoint batch.** L'historique complet ne se récupère pas via l'API :
   amorçage via BigQuery `hacker_news`, puis flux incrémental par id via l'API.
3. **Représentativité.** Contenu anglophone et communautaire (tech) → non
   représentatif pour toute généralisation « sentiment » ou société.
4. **Champs nullables.** `by` (comptes supprimés), `url` (« Ask HN » sans lien).
