# known_issues — amazon-reviews (ce que l'aval doit gérer)

1. **Pas d'API temps réel (majeur).** La source n'expose aucune API de flux : ce
   sont des fichiers `.jsonl.gz` **par catégorie**, en téléchargement direct
   depuis le McAuley lab. L'amorçage se fait par streaming/DL direct, pas par un
   flux incrémental live. Toute mise à jour = re-téléchargement de la catégorie.
2. **Chargeur HuggingFace `datasets` cassé (majeur).** Le loader
   `McAuley-Lab/Amazon-Reviews-2023` est **cassé sur les versions récentes** de
   `datasets`. Solutions : **épingler `datasets==2.17`**, ou (retenu ici)
   **télécharger/streamer en direct** les `.jsonl.gz`. Ne pas supposer que
   `load_dataset(...)` fonctionne tel quel.
3. **`timestamp` en MILLISECONDES epoch (piège d'unité).** Ex. `1588687728923`.
   Il faut **diviser par 1000** avant `datetime.fromtimestamp`, sinon les dates
   partent en l'an ~52000 et le partitionnement year/month est corrompu.
4. **Fuite temporelle sur `helpful_vote`.** Ce compteur **s'accumule après la
   publication** de l'avis → c'est une **cible** potentielle, pas une feature
   d'entrée. M3 : split train/test **par `datetime_utc`**, features (titre,
   texte) gelées à l'instant de publication. Le label de sentiment est `rating`.
5. **Déséquilibre & biais.** Forte sur-représentation des avis **5★** (≈ 57 %
   dans l'échantillon) → accuracy trompeuse, prévoir des métriques par classe.
   `verified_purchase` biaisé selon la catégorie. Contenu **anglophone** →
   non représentatif pour généraliser un « sentiment » hors périmètre e-commerce.
6. **Licence — packaging MIT + Amazon Customer Reviews ToU (texte).** Le dataset
   (packaging McAuley Lab) est sous **licence MIT**, mais le **texte des avis**
   reste soumis aux **Amazon Customer Reviews Terms of Use** : toute
   redistribution du texte suppose d'accepter la politique d'Amazon. **Citation
   obligatoire** : Hou et al., *« Bridging Language and Items for Retrieval and
   Recommendation »*, ACL 2024. Contrainte **cruciale pour M4** (produit public :
   pas d'usage contraire aux ToU d'Amazon). *(NB : la mention « CC BY-SA » qui
   circulait était erronée.)*

## Autres points pour M2 (non bloquants)
- **Petits fichiers.** L'échantillon de 2 000 lignes produit **140 fichiers** de
  partition (une par couple year/month présent). À l'échelle réelle, M2 devra
  **compacter** (coalesce) pour éviter le « small files problem » sur Spark/HDFS.
- **Reco au niveau produit.** `asin` = variante, `parent_asin` = produit parent.
  Agréger les avis au niveau `parent_asin` avant de construire la matrice
  utilisateur × produit.
- **Doublons / spam.** Le corpus contient des avis dupliqués et de possibles
  faux avis ; un dédoublonnage (`user_id` + `asin` + `text`) est recommandé.
