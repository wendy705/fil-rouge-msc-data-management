# known_issues — nyc-taxis (ce que l'aval doit gérer)

Pièges détectés à l'ingestion, chiffrés sur la tranche de démonstration
(5 000 premières lignes de `yellow_tripdata_2024-01.parquet`). Les taux sont
indicatifs : ils explosent sur le fichier complet et varient selon le mois.

1. **Fuseau horaire local (majeur).** Les horodatages TLC sont en **heure locale
   de New York** (wall clock naïf), pas en UTC. On les localise en
   `America/New_York` puis on convertit en UTC (contrat §2). Autour des
   transitions d'heure d'été, l'heure locale est **ambiguë** (retour à l'heure
   d'hiver, 1 h–2 h en double) ou **inexistante** (passage à l'heure d'été) :
   ces rares lignes reçoivent `NaT` en UTC. À arbitrer explicitement en aval si
   le mois traité contient une transition (mars / novembre).

2. **Effet de bord de mois.** Un fichier mensuel `YYYY-MM` contient des trajets
   dont le pickup est en fin du mois précédent (ici **9 lignes** en `2023-12`
   dans les 5 000 premières). La partition étant dérivée de l'heure locale de
   pickup, une petite partition voisine (`year=2023/month=12`) apparaît — c'est
   voulu et fidèle à la source. M2 doit tolérer ces partitions marginales.

3. **Valeurs aberrantes / montants négatifs.** Sur la tranche : **65/5000**
   trajets à `fare_amount` **négatif** (annulations, litiges, remboursements),
   **65** à `trip_distance == 0` (compteur non enclenché), **1** durée `<= 0` et
   **2** durées `> 180 min` (max observé ≈ **1 435 min**, soit ~24 h). Filtrer/
   borner avant tout entraînement (durée, distance, tarif, `total_amount`).

4. **`passenger_count` non fiable.** Champ **saisi manuellement** par le
   chauffeur : **58/5000** lignes à `0` passager (et `null` fréquent sur d'autres
   mois). Ne pas l'utiliser comme feature de confiance ni comme filtre dur.

5. **Biais du pourboire (`tip_amount`).** Les pourboires **en espèces ne sont pas
   enregistrés** : seul le paiement carte porte un `tip_amount` > 0. Toute tâche
   « classification/prédiction du pourboire » doit conditionner sur
   `payment_type` (carte) sous peine d'un biais massif — variable non incluse
   ici, à récupérer du fichier brut si besoin.

## Vigilances de cadrage (non bloquantes pour l'ingestion, mais à porter en M2/M3)

- **Jeu très « tutorialisé ».** L'originalité ne vient pas du dataset seul :
  exiger un **angle de fusion** (météo NOAA, calendrier d'événements/jours
  fériés, **congestion pricing Manhattan 2025**) — sinon rendu générique.
- **Pas de flux temps réel** côté TLC (publication mensuelle en différé) → le
  volet streaming de M2 sera **simulé** (rejeu horodaté de l'historique).
- **Granularité spatiale = zone**, jamais GPS : 265 `LocationID` du shapefile
  *Taxi Zone*. Toute jointure géographique passe par ce shapefile, pas par des
  coordonnées.
- **Ruptures de schéma dans le temps.** Avant 2016 les fichiers portaient des
  coordonnées lat/lon (`pickup_longitude`…) au lieu de `PULocationID` ; les noms
  de colonnes diffèrent entre `yellow` (`tpep_`), `green` (`lpep_`) et `fhvhv`.
  Le pipeline gère `yellow`/`green` ; `fhvhv` a un schéma distinct (pas de
  `fare_amount`/`passenger_count`).
- **Unités.** Distances en **miles**, montants en **USD** : convertir/annoter
  avant toute comparaison internationale.
