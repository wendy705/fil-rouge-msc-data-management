#!/usr/bin/env python3
"""Référence M1 — Sujet B · OpenAQ (API REST v3, clé gratuite requise).

Démontre un sourcing conforme au Contrat M1 → M2 :
  - consomme l'API OpenAQ v3 (auth par en-tête `X-API-Key`, quota 60 req/min) ;
  - construit un DataFrame typé au schéma cible, horodatage en UTC ;
  - écrit en Parquet partitionné country/date + échantillon + MANIFEST ;
  - documente le chemin BULK (archive S3 publique, accès non signé via boto3).

⚠ NON EXÉCUTÉ ICI.
  Le chemin API réel nécessite une clé gratuite OPENAQ_API_KEY (variable
  d'environnement — JAMAIS en dur, JAMAIS committée). Le chemin bulk nécessite
  boto3 (non installé dans cet environnement de démonstration).
  → Sans clé, le script bascule sur un échantillon SYNTHÉTIQUE clairement
    étiqueté (`--synthetic`) qui respecte le schéma cible, afin d'amorcer M2 sur
    la bonne FORME de données. Ces valeurs ne sont PAS des mesures réelles.

⚠ Vigilances métier (voir known_issues.md) :
  - LICENCE PAR FOURNISSEUR : chaque station a sa licence ; l'attribution est
    obligatoire, en particulier pour une application publique.
  - Quota 60 req/min : les extractions MASSIVES (2+ milliards de mesures, 141
    pays) passent par l'archive S3, PAS par l'API.
  - Nettoyage lourd : capteurs hétérogènes, unités, lacunes, fuseaux horaires.

Lancement :
    # 1) échantillon SYNTHÉTIQUE (aucune clé requise — ce qui est exécuté ici) :
    python ingest_openaq.py --synthetic

    # 2) ingestion réelle via l'API v3 (nécessite la clé) :
    export OPENAQ_API_KEY="votre_cle_gratuite"      # Windows : setx OPENAQ_API_KEY ...
    python ingest_openaq.py --countries FR,IT,DE --max-pages 2
"""
from __future__ import annotations

import argparse
import math
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from filrouge import manifest, net, writers  # noqa: E402

API = "https://api.openaq.org/v3"

# Schéma cible (ordre des colonnes de la sortie brute, hors clés de partition).
SCHEMA_COLS = [
    "location_id", "sensor_id", "parameter", "value", "unit",
    "datetime_utc", "latitude", "longitude", "country_iso", "provider",
]


# --------------------------------------------------------------------------- #
# Chemin API v3 (auth X-API-Key + RateLimiter 60 req/min + pagination)         #
# --------------------------------------------------------------------------- #
def _auth_headers(api_key: str) -> dict:
    """En-tête d'authentification OpenAQ v3. La clé vient de l'environnement."""
    return {"X-API-Key": api_key}


def fetch_locations(
    iso: str,
    api_key: str,
    limiter: net.RateLimiter,
    *,
    page_limit: int = 1000,
    max_pages: int | None = None,
):
    """Liste les stations d'un pays via /v3/locations, paginé.

    `iso` : code ISO-3166 alpha-2 (FR, IT, DE…). Chaque station porte ses
    coordonnées, son pays, son fournisseur (licence !) et ses capteurs.
    """
    def fetch_page(page: int) -> list:
        data = net.get_json(
            f"{API}/locations",
            params={"iso": iso, "limit": page_limit, "page": page},
            headers=_auth_headers(api_key),
            limiter=limiter,
        )
        return data.get("results", [])

    return net.paginate(fetch_page, max_pages=max_pages)


def fetch_measurements(
    sensor_id: int,
    date_from: str,
    date_to: str,
    api_key: str,
    limiter: net.RateLimiter,
    *,
    page_limit: int = 1000,
    max_pages: int | None = None,
):
    """Mesures d'un capteur via /v3/sensors/{id}/measurements, paginé.

    Les bornes `date_from` / `date_to` sont des horodatages ISO-8601 UTC.
    """
    def fetch_page(page: int) -> list:
        data = net.get_json(
            f"{API}/sensors/{sensor_id}/measurements",
            params={
                "date_from": date_from,
                "date_to": date_to,
                "limit": page_limit,
                "page": page,
            },
            headers=_auth_headers(api_key),
            limiter=limiter,
        )
        return data.get("results", [])

    return net.paginate(fetch_page, max_pages=max_pages)


def _location_meta(loc: dict) -> dict:
    """Extrait les métadonnées stables d'une station (défensif : .get)."""
    coords = loc.get("coordinates") or {}
    country = loc.get("country") or {}
    provider = loc.get("provider") or {}
    return {
        "location_id": loc.get("id"),
        "latitude": coords.get("latitude"),
        "longitude": coords.get("longitude"),
        "country_iso": country.get("code"),
        "provider": provider.get("name"),  # ⚠ porteur de la licence / attribution
    }


def _measurement_row(m: dict, meta: dict, sensor_id: int, sparam: dict) -> dict:
    """Aplati une mesure v3 vers une ligne du schéma cible."""
    param = m.get("parameter") or {}
    period = m.get("period") or {}
    # v3 : l'horodatage UTC est sous period.datetimeFrom.utc (ou date.utc).
    dt_utc = (period.get("datetimeFrom") or {}).get("utc") or (
        m.get("date") or {}
    ).get("utc")
    return {
        "location_id": meta["location_id"],
        "sensor_id": sensor_id,
        "parameter": param.get("name") or sparam.get("name"),
        "value": m.get("value"),
        "unit": param.get("units") or sparam.get("units"),
        "datetime_utc": dt_utc,
        "latitude": meta["latitude"],
        "longitude": meta["longitude"],
        "country_iso": meta["country_iso"],
        "provider": meta["provider"],
    }


def ingest_api(
    countries: list[str],
    date_from: str,
    date_to: str,
    api_key: str,
    limiter: net.RateLimiter,
    max_pages: int | None,
) -> pd.DataFrame:
    """Ingestion réelle : pays → stations → capteurs → mesures.

    ⚠ Non exécuté dans cet environnement (nécessite OPENAQ_API_KEY). Le code est
    complet et prêt à tourner dès qu'une clé gratuite est fournie.
    """
    rows: list[dict] = []
    for iso in countries:
        for loc in fetch_locations(iso, api_key, limiter, max_pages=max_pages):
            meta = _location_meta(loc)
            for sensor in loc.get("sensors") or []:
                sensor_id = sensor.get("id")
                sparam = sensor.get("parameter") or {}
                for m in fetch_measurements(
                    sensor_id, date_from, date_to, api_key, limiter,
                    max_pages=max_pages,
                ):
                    rows.append(_measurement_row(m, meta, sensor_id, sparam))
    return _finalize(pd.DataFrame(rows))


# --------------------------------------------------------------------------- #
# Chemin BULK : archive S3 publique (accès NON SIGNÉ via boto3)                #
# --------------------------------------------------------------------------- #
def download_bulk_s3(location_id: int, year: int, out_dir: str | Path) -> list[Path]:
    """Extraction MASSIVE via l'archive S3 publique OpenAQ (accès NON SIGNÉ).

    Pourquoi ce chemin : l'API v3 plafonne à 60 req/min — inadaptée aux 2+
    milliards de mesures. OpenAQ publie une archive S3 PUBLIQUE, partitionnée,
    accessible sans identifiants (requêtes NON SIGNÉES) :

        bucket : openaq-data-archive            (région us-east-1)
        clés   : records/csv.gz/locationid=<id>/year=<yyyy>/month=<mm>/*.csv.gz

    ⚠ Nécessite boto3 (NON installé dans cet environnement de démonstration —
    voir requirements.txt, ligne `boto3` à décommenter). Import LOCAL volontaire
    pour que le module reste importable sans boto3.
    """
    try:
        import boto3
        from botocore import UNSIGNED
        from botocore.config import Config
    except ImportError as exc:  # boto3 absent ici : message explicite, pas de crash au import
        raise SystemExit(
            "boto3 requis pour le chemin S3 bulk — `pip install boto3`. "
            "Non installé dans cet environnement de démonstration."
        ) from exc

    # signature_version=UNSIGNED → aucune clé AWS requise (bucket public).
    s3 = boto3.client("s3", config=Config(signature_version=UNSIGNED))
    bucket = "openaq-data-archive"
    prefix = f"records/csv.gz/locationid={location_id}/year={year}/"
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    downloaded: list[Path] = []
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            dest = out_dir / Path(key).name
            s3.download_file(bucket, key, str(dest))
            downloaded.append(dest)
    return downloaded


# --------------------------------------------------------------------------- #
# Échantillon SYNTHÉTIQUE (déterministe) — structure uniquement                #
# --------------------------------------------------------------------------- #
def build_synthetic(n_rows: int = 500) -> pd.DataFrame:
    """Génère un échantillon SYNTHÉTIQUE déterministe au schéma cible.

    ⚠ Données NON RÉELLES — structure uniquement. Ne JAMAIS présenter ces
    valeurs comme des mesures OpenAQ réelles. But : amorcer M2 sur la bonne
    FORME (schéma, types, partitionnement) sans clé ni téléchargement.

    Déterminisme : graine fixe (random.seed(42)) + horodatages fixes (aucun
    appel à l'heure système). Deux exécutions produisent le même fichier.
    """
    random.seed(42)
    # 3 pays, une station chacun, coordonnées plausibles.
    stations = [
        {"country_iso": "FR", "location_id": 2001, "latitude": 48.8566,
         "longitude": 2.3522, "provider": "Airparif"},
        {"country_iso": "IT", "location_id": 3001, "latitude": 45.4642,
         "longitude": 9.1900, "provider": "ARPA Lombardia"},
        {"country_iso": "DE", "location_id": 4001, "latitude": 52.5200,
         "longitude": 13.4050, "provider": "Umweltbundesamt"},
    ]
    # 3 polluants, tous rapportés en µg/m³ (cas simple ; le réel mélange ppb/ppm).
    pollutants = [
        {"name": "pm25", "offset": 1, "base": 12.0, "amp": 8.0, "noise": 3.0},
        {"name": "no2", "offset": 2, "base": 30.0, "amp": 18.0, "noise": 6.0},
        {"name": "o3", "offset": 3, "base": 60.0, "amp": 28.0, "noise": 8.0},
    ]
    base_day = datetime(2026, 9, 13, 0, 0, tzinfo=timezone.utc)

    rows: list[dict] = []
    hour = 0
    while len(rows) < n_rows:
        ts = base_day + timedelta(hours=hour)
        for st in stations:
            for pol in pollutants:
                if len(rows) >= n_rows:
                    break
                # cycle diurne + bruit borné (déterministe via la graine)
                diurnal = pol["amp"] * math.sin((ts.hour / 24.0) * 2 * math.pi)
                noise = random.uniform(-pol["noise"], pol["noise"])
                value = round(max(0.0, pol["base"] + diurnal + noise), 1)
                rows.append({
                    "location_id": st["location_id"],
                    "sensor_id": st["location_id"] * 10 + pol["offset"],
                    "parameter": pol["name"],
                    "value": value,
                    "unit": "µg/m³",
                    "datetime_utc": ts,
                    "latitude": st["latitude"],
                    "longitude": st["longitude"],
                    "country_iso": st["country_iso"],
                    "provider": st["provider"],
                })
            if len(rows) >= n_rows:
                break
        hour += 1
    return _finalize(pd.DataFrame(rows))


# --------------------------------------------------------------------------- #
# Typage + clés de partition (contrat §2)                                      #
# --------------------------------------------------------------------------- #
def _finalize(df: pd.DataFrame) -> pd.DataFrame:
    """Types explicites + colonnes de partition country/date (contrat §2)."""
    if df.empty:
        return df
    df["datetime_utc"] = pd.to_datetime(df["datetime_utc"], utc=True)
    for c in ("value", "latitude", "longitude"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
    for c in ("location_id", "sensor_id"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    for c in ("parameter", "unit", "country_iso", "provider"):
        df[c] = df[c].astype("string")
    # Clés de partition (contrat OpenAQ : country/date). Dérivées, non secrètes.
    df["country"] = df["country_iso"].astype("string")
    df["date"] = df["datetime_utc"].dt.strftime("%Y-%m-%d").astype("string")
    return df[SCHEMA_COLS + ["country", "date"]]


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Ingestion OpenAQ (API v3) — référence M1 Sujet B."
    )
    ap.add_argument("--countries", default="FR,IT,DE",
                    help="codes ISO-3166 alpha-2, séparés par des virgules")
    ap.add_argument("--date-from", default="2026-09-01T00:00:00Z")
    ap.add_argument("--date-to", default="2026-09-15T00:00:00Z")
    ap.add_argument("--max-pages", type=int, default=None,
                    help="limite de pagination (démonstration ; None = tout)")
    ap.add_argument("--synthetic", action="store_true",
                    help="génère un échantillon SYNTHÉTIQUE (aucune clé requise) "
                         "— comportement par défaut si OPENAQ_API_KEY est absente")
    ap.add_argument("--rows", type=int, default=500,
                    help="nombre de lignes de l'échantillon synthétique")
    ap.add_argument("--out", default=str(Path(__file__).parent / "sample_output"))
    ap.add_argument("--extracted-at", default="2026-09-15T14:03:22Z")
    args = ap.parse_args()

    out_base = Path(args.out)
    raw_dir = out_base / "raw" / "openaq"

    api_key = os.environ.get("OPENAQ_API_KEY")
    use_synthetic = args.synthetic or not api_key

    if use_synthetic:
        if not args.synthetic:
            print("[!] OPENAQ_API_KEY absente → bascule sur l'échantillon SYNTHÉTIQUE.")
        print("[!] ÉCHANTILLON SYNTHÉTIQUE — structure uniquement, PAS des mesures réelles.")
        df = build_synthetic(args.rows)
        notes = (
            "échantillon SYNTHÉTIQUE — structure uniquement, pas des mesures "
            "réelles. Généré avec random.seed(42) et horodatages fixes pour "
            "amorcer M2 sur le bon schéma. Volume cible réel : 2+ milliards de "
            "mesures, 141 pays — extraction massive via l'archive S3 publique "
            "(openaq-data-archive), pas via l'API. Licence PAR FOURNISSEUR."
        )
    else:
        limiter = net.RateLimiter(per_minute=60)  # quota OpenAQ v3
        countries = [c.strip().upper() for c in args.countries.split(",") if c.strip()]
        df = ingest_api(
            countries, args.date_from, args.date_to, api_key, limiter, args.max_pages
        )
        notes = (
            "Flux via API v3 (auth X-API-Key, 60 req/min). Extraction massive "
            "(2+ Md mesures, 141 pays) -> archive S3 publique openaq-data-archive "
            "(boto3 non signé). Licence PAR FOURNISSEUR : gérer l'attribution."
        )

    writers.write_parquet_partitioned(df, raw_dir, ["country", "date"])
    df.head(1000).to_parquet(out_base / "openaq_sample.parquet", index=False)

    dates = df["datetime_utc"].dropna()
    man = manifest.build_manifest(
        source="openaq",
        subject_code="B",
        extracted_at_utc=args.extracted_at,
        date_from=str(dates.min().date()) if not dates.empty else "n/a",
        date_to=str(dates.max().date()) if not dates.empty else "n/a",
        partition_scheme="country/date",
        record_count=len(df),
        data_dir=raw_dir,
        known_issues_count=5,
        notes=notes,
    )
    manifest.write_manifest(man, out_base)
    print(f"[OK] {len(df)} mesures -> {raw_dir}")
    print(f"     période : {man['date_range']}")


if __name__ == "__main__":
    main()
