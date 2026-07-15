# known_issues — movielens (ce que l'aval doit gérer)

1. **Licence NON COMMERCIALE (majeur — décisif pour M4).** MovieLens est diffusé
   par GroupLens pour la recherche et l'enseignement uniquement. Aucun
   **déploiement public commercial** du jeu ni d'un modèle qui en dérive n'est
   autorisé. À arbitrer explicitement avant toute mise en production M4.
2. **« Big data » = coût de CALCUL, pas volume.** 239 Mo tiennent sur un laptop.
   La justification « passage à l'échelle » est le **coût d'un ALS** (factorisation
   matricielle) sur 32 M notes × milliers de films : mémoire et itérations, pas
   taille de fichier. À ne pas maquiller en problème de volumétrie.
3. **Enrichissement TMDB non exécuté ici.** `enrich_with_tmdb()` existe mais
   nécessite `TMDB_API_KEY` (clé gratuite). Sans clé → non appelé (signalé au run).
   En l'activant : discipline quota (1 requête par film **distinct**, pas par note)
   et gestion des `tmdbId` manquants dans `links.csv`.
4. **Fuite temporelle / évaluation.** Un utilisateur note un film **après** sa
   sortie et son historique s'accumule. M3 : split train/test **par
   `timestamp_unix`** (pas aléatoire), sinon on évalue en connaissant le futur.
5. **Champs nullables & genres.** `title`/`genres` nulls si le `movieId` manque de
   `movies.csv` ; `genres` peut valoir `(no genres listed)`. Chaîne `|`-séparée à
   éclater côté aval. Le `title` embarque l'année de sortie dans le texte
   (`Toy Story (1995)`) — à parser si besoin.

## Piège de reproductibilité
- `ml-latest-small` (démo) et `ml-latest` sont **mis à jour dans le temps** par
  GroupLens : deux téléchargements peuvent différer. Le jeu **cible** `ml-32m` est
  une **release figée** (recommandé pour des résultats reproductibles).
