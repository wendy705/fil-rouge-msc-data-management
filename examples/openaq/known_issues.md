# known_issues — openaq (ce que l'aval doit gérer)

> ⚠ **Échantillon versionné SYNTHÉTIQUE.** `sample_output/` ne contient **pas** de
> mesures réelles : il valide la FORME (schéma, types, partitionnement) pour que M2
> démarre. Les 5 pièges ci-dessous concernent la **source réelle** OpenAQ v3/S3.

1. **Licence PAR FOURNISSEUR (majeur).** Chaque station relève d'un fournisseur
   (`provider`) avec sa **propre licence** (souvent CC BY, parfois plus restrictive).
   L'**attribution est obligatoire**, en particulier pour une **application publique**.
   M2/M3 : conserver `provider` jusqu'au produit final et générer les attributions ;
   ne pas agréger des fournisseurs aux licences incompatibles sans vérification.

2. **Quota API 60 req/min → pas d'extraction massive via l'API.** L'API v3
   (`RateLimiter(per_minute=60)`) convient au flux récent et aux tests, pas aux 2+
   milliards de mesures. Le **bulk passe par l'archive S3 publique**
   (`openaq-data-archive`, accès **non signé** via boto3, partitionnée
   `locationid=/year=/month=`). Stratégie retenue : API pour l'incrémental, S3 pour
   l'historique de masse (voir `download_bulk_s3` dans `ingest_openaq.py`).

3. **Unités hétérogènes.** `value` peut être en `µg/m³`, mais aussi en `ppm`/`ppb`
   selon le capteur et le polluant. **Toute analyse ML exige une normalisation
   préalable** (conversion vers une unité de référence par polluant, avec la
   température/pression quand la conversion en dépend). Ne jamais mélanger les
   unités sans conversion.

4. **Lacunes temporelles.** Capteurs hors service, maintenance, jours sans mesure →
   séries **discontinues**. M2/M3 : ré-échantillonnage explicite, gestion des trous
   (interpolation bornée ou masquage), ne pas supposer un pas horaire régulier.

5. **Fuseaux horaires / horodatage.** L'API expose des horodatages **UTC** et locaux.
   Le pipeline ne retient **que l'UTC** (`datetime_utc`). Piège aval : joindre des
   séries sur l'heure locale introduit des décalages selon les pays → toujours
   raisonner en UTC, convertir en local seulement pour l'affichage.

## Rappel anti-confusion (échantillon)
- Les valeurs de `sample_output/` sont **générées** (`random.seed(42)`, horodatages
  fixes) : reproductibles mais **fictives**. Ne jamais les présenter comme des
  mesures OpenAQ. Le lot réel se produit avec `OPENAQ_API_KEY` (API) et/ou `boto3` (S3).
