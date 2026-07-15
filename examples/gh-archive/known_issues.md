# known_issues — gh-archive (ce que l'aval doit gérer)

1. **Fichiers horaires manquants (majeur).** Certaines heures sont absentes du
   serveur (maintenance, incident d'archivage) → HTTP 404 ou timeout. Le
   pipeline **journalise et saute** l'heure (`fetch_hour` renvoie `[]`), il ne
   plante pas. M2 : traiter les lacunes horaires comme normales, ne pas supposer
   24 fichiers par jour. *Détail d'implémentation : un 404 est ici retenté par
   `net.get` avant d'être remonté en `RuntimeError` puis traité comme lacune —
   correct mais quelques secondes perdues par heure manquante.*
2. **Discipline COÛT BigQuery (majeur).** L'historique complet (~3,1 Md
   événements) se sert via le dataset public `githubarchive`. Requêtes
   **partitionnées par JOUR** (`day` sharded tables `githubarchive.day.YYYYMMDD`
   ou `githubarchive.month.YYYYMM`), **projection de colonnes explicite**,
   **JAMAIS `SELECT *`** : la facturation se fait au volume d'octets scannés.
   Un `SELECT *` sur un mois lit des dizaines de Go inutiles.
3. **Fort déséquilibre de classes.** `PushEvent` domine (~64 % sur l'échantillon
   observé) ; les types utiles à certaines tâches sont minoritaires
   (`WatchEvent` ~3,5 %, `IssuesEvent` ~1,3 % ici — variable selon l'heure).
   ⚠ Le brut du sujet annonçait `WatchEvent ~0,1 %` : **non vérifié sur cette
   heure** (mesuré à ~3,5 %). À mesurer sur le mois complet en M3, puis gérer
   par rééchantillonnage / pondération de classes.
4. **Fuite temporelle (majeur, jumeau du sujet HN).** Pour « prévision de la
   croissance des étoiles », le nombre d'étoiles s'**accumule** via les futurs
   `WatchEvent`. Compter des étoiles postérieures à l'instant de prédiction =
   fuite du futur. Règle : **split train/test par `created_at`**, features
   gelées à l'instant de l'événement.
5. **Hétérogénéité du `payload`.** La structure de `payload` varie fortement
   selon `type`. On n'aplatit qu'un sous-ensemble déclaré ; `action` et
   `pr_merged` sont **null** pour les types qui ne les portent pas (ex.
   `pr_merged` seulement sur `PullRequestEvent`). Ne pas interpréter un null
   comme une absence de donnée : c'est une absence de champ pour ce type.
6. **Empreinte de démonstration plafonnée.** Ce lot n'écrit que les 5 000
   premiers événements d'**une seule heure** (`--max-events`), pour garder le
   dépôt petit. Ce n'est **pas** représentatif de la volumétrie réelle
   (~107 M/mois) ni de la couverture temporelle : M2 rejoue à l'échelle sur la
   fenêtre voulue (`--date`, `--hours`) ou via BigQuery.
