#!/usr/bin/env python3
"""Référence M1 — Sujet A · Trajets de taxis NYC (TLC, Parquet CloudFront, sans auth).

Démontre un sourcing conforme au Contrat M1 → M2 :
  - télécharge un fichier Parquet mensuel officiel de la TLC (URL prévisible,
    SANS clé, SANS authentification) via CloudFront ;
  - construit un DataFrame typé, dérive `duration_min` et les clés de partition
    `year`/`month`, convertit les horodatages en UTC ;
  - écrit en Parquet partitionné year/month + échantillon + MANIFEST.

⚠ Vigilances pédagogiques (à transmettre en M2/M3) :
  1. Les horodatages TLC sont en HEURE LOCALE de New York (wall clock, naïfs).
     On les localise en America/New_York puis on convertit en UTC (contrat §2).
     Les clés de partition `year`/`month` sont dérivées de l'heure LOCALE (pour
     coller au découpage mensuel des fichiers TLC) — voir known_issues.md.
  2. Jeu très « tutorialisé » : l'angle original attendu vient d'une FUSION
     externe (météo, événements, congestion pricing 2025), pas du dataset seul.
  3. Pas de flux temps réel côté TLC → le streaming sera SIMULÉ en M2.
  4. Géolocalisation au niveau ZONE uniquement (PULocationID/DOLocationID, 265
     zones du shapefile Taxi Zone) — jamais de coordonnées GPS.

Échelle : ~3 milliards de trajets depuis 2009 (multi-Go → Spark/cloud justifié).
M1 amorce le pipeline sur UNE tranche de démonstration ; le volume cible réel
est documenté dans le MANIFEST. Le fichier mensuel complet (~50 Mo, ~3 M lignes)
n'est PAS committé : il vit dans un cache local (data/raw git-ignoré).

Lancement :
    python ingest_nyc_taxis.py --taxi-type yellow --year 2024 --month 1 --limit 5000
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from filrouge import manifest, net, writers  # noqa: E402

# Diffusion CloudFront officielle de la NYC TLC (aucune auth, URLs prévisibles).
BASE_URL = "https://d37ci6vzurychx.cloudfront.net/trip-data"

# Fuseau des horodatages TLC : heure locale de New York (wall clock naïf).
TZ_NY = "America/New_York"

# Noms des colonnes d'horodatage selon le type de taxi (le reste du schéma
# yellow/green est aligné sur les champs métier ci-dessous).
DATETIME_COLS = {
    "yellow": ("tpep_pickup_datetime", "tpep_dropoff_datetime"),
    "green": ("lpep_pickup_datetime", "lpep_dropoff_datetime"),
}

# Colonnes métier conservées (schéma de sortie stable, indépendant du type).
KEEP = [
    "passenger_count",
    "trip_distance",
    "PULocationID",
    "DOLocationID",
    "fare_amount",
    "tip_amount",
    "total_amount",
]


def build_url(taxi_type: str, year: int, month: int) -> str:
    """Construit l'URL prévisible du fichier mensuel TLC (pas de scraping)."""
    fname = f"{taxi_type}_tripdata_{year:04d}-{month:02d}.parquet"
    return f"{BASE_URL}/{fname}"


def download_month(taxi_type: str, year: int, month: int, cache_dir: Path) -> Path:
    """Télécharge (avec cache) le fichier mensuel complet vers `cache_dir`.

    Réutilise `net.get` (retries + backoff sur 429/5xx). Le fichier complet
    (~50 Mo) reste dans le cache local git-ignoré ; SEULE une tranche de
    démonstration sera écrite dans sample_output/.
    """
    url = build_url(taxi_type, year, month)
    dest = cache_dir / f"{taxi_type}_tripdata_{year:04d}-{month:02d}.parquet"
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    resp = net.get(url, timeout=180)  # binaire volumineux → timeout large
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(resp.content)
    return dest


def read_head(path: Path, n: int) -> pd.DataFrame:
    """Lit efficacement les `n` premières lignes du Parquet (par row-groups).

    Évite de charger ~3 M lignes en mémoire : on itère par lots et on s'arrête
    dès qu'on a `n` lignes (empreinte committée volontairement petite).
    """
    pf = pq.ParquetFile(path)
    frames: list[pd.DataFrame] = []
    total = 0
    for batch in pf.iter_batches(batch_size=min(n, 65536)):
        frames.append(batch.to_pandas())
        total += batch.num_rows
        if total >= n:
            break
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return df.head(n)


def transform(df: pd.DataFrame, taxi_type: str) -> pd.DataFrame:
    """Normalise le schéma TLC brut vers la sortie contractuelle.

    - dérive `duration_min` (heure locale, wall clock) ;
    - convertit pickup/dropoff en UTC (localisation NY puis tz_convert) ;
    - dérive les clés de partition `year`/`month` depuis l'heure LOCALE de pickup ;
    - force des types explicites (contrat §2 : pas de tout-en-string).
    """
    pu_col, do_col = DATETIME_COLS[taxi_type]
    out = pd.DataFrame()

    # Horodatages bruts = heure locale NY, naïfs.
    pu_local = pd.to_datetime(df[pu_col])
    do_local = pd.to_datetime(df[do_col])

    # duration_min : durée « horloge murale » (dropoff - pickup) avant conversion.
    out["duration_min"] = (do_local - pu_local).dt.total_seconds() / 60.0

    # Conversion en UTC (contrat §2). ambiguous/nonexistent = NaT autour des
    # transitions d'heure d'été (cas rares documentés dans known_issues.md).
    pu_utc = pu_local.dt.tz_localize(
        TZ_NY, ambiguous="NaT", nonexistent="NaT"
    ).dt.tz_convert("UTC")
    do_utc = do_local.dt.tz_localize(
        TZ_NY, ambiguous="NaT", nonexistent="NaT"
    ).dt.tz_convert("UTC")
    out["pickup_datetime_utc"] = pu_utc
    out["dropoff_datetime_utc"] = do_utc

    # Champs métier conservés + typage explicite.
    for col in KEEP:
        out[col] = df[col] if col in df.columns else pd.NA
    for col in ("passenger_count", "PULocationID", "DOLocationID"):
        out[col] = pd.to_numeric(out[col], errors="coerce").astype("Int64")
    for col in ("trip_distance", "fare_amount", "tip_amount", "total_amount"):
        out[col] = pd.to_numeric(out[col], errors="coerce").astype("float64")

    # Clés de partition dérivées de l'heure LOCALE de pickup (colle au découpage
    # mensuel des fichiers TLC ; sinon les trajets de fin de mois basculeraient).
    out["year"] = pu_local.dt.year.astype("Int64")
    out["month"] = pu_local.dt.month.astype("Int64")

    # Ordre de colonnes stable et lisible.
    return out[
        [
            "pickup_datetime_utc",
            "dropoff_datetime_utc",
            "passenger_count",
            "trip_distance",
            "PULocationID",
            "DOLocationID",
            "fare_amount",
            "tip_amount",
            "total_amount",
            "duration_min",
            "year",
            "month",
        ]
    ]


def synthetic_df(n: int) -> pd.DataFrame:
    """Génère une tranche SYNTHÉTIQUE (repli si le téléchargement échoue).

    Clairement étiquetée comme synthétique dans le MANIFEST : sert uniquement à
    ce que le dossier reste complet et vérifiable hors ligne.
    """
    import numpy as np

    rng = np.random.default_rng(42)
    base = pd.Timestamp("2024-01-01 00:00:00")
    pu_local = base + pd.to_timedelta(rng.integers(0, 31 * 24 * 60, n), unit="m")
    dur = rng.gamma(2.0, 6.0, n)  # minutes
    do_local = pu_local + pd.to_timedelta(dur, unit="m")
    raw = pd.DataFrame(
        {
            "tpep_pickup_datetime": pu_local,
            "tpep_dropoff_datetime": do_local,
            "passenger_count": rng.integers(1, 5, n),
            "trip_distance": np.round(rng.gamma(2.0, 1.5, n), 2),
            "PULocationID": rng.integers(1, 264, n),
            "DOLocationID": rng.integers(1, 264, n),
            "fare_amount": np.round(5 + dur * 0.5, 2),
            "tip_amount": np.round(rng.gamma(1.5, 1.2, n), 2),
            "total_amount": np.round(8 + dur * 0.6, 2),
        }
    )
    return transform(raw, "yellow")


def main() -> None:
    ap = argparse.ArgumentParser(description="Ingestion TLC NYC (référence M1, Sujet A).")
    ap.add_argument("--taxi-type", default="yellow", choices=sorted(DATETIME_COLS))
    ap.add_argument("--year", type=int, default=2024)
    ap.add_argument("--month", type=int, default=1)
    ap.add_argument("--limit", type=int, default=5000, help="lignes de la tranche committée")
    ap.add_argument("--sample-rows", type=int, default=1000)
    ap.add_argument(
        "--cache-dir",
        default=str(Path(tempfile.gettempdir()) / "filrouge_nyc_taxis"),
        help="cache du fichier mensuel complet (NON committé)",
    )
    ap.add_argument("--out", default=str(Path(__file__).parent / "sample_output"))
    # Horodatage figé par défaut → MANIFEST reproductible en correction.
    ap.add_argument("--extracted-at", default="2026-09-15T14:03:22Z")
    args = ap.parse_args()

    out_base = Path(args.out)
    raw_dir = out_base / "raw" / "nyc-taxis"
    cache_dir = Path(args.cache_dir)

    synthetic = False
    try:
        src = download_month(args.taxi_type, args.year, args.month, cache_dir)
        raw = read_head(src, args.limit)
        df = transform(raw, args.taxi_type)
    except Exception as exc:  # réseau indisponible → repli synthétique étiqueté
        print(f"[WARN] téléchargement/lecture impossible ({exc!r}) → tranche SYNTHÉTIQUE")
        synthetic = True
        df = synthetic_df(args.limit)

    writers.write_parquet_partitioned(df, raw_dir, ["year", "month"])
    df.head(args.sample_rows).to_parquet(
        out_base / "nyc-taxis_sample.parquet", index=False
    )

    dates = df["pickup_datetime_utc"].dropna()
    notes = (
        f"Tranche de démonstration : {len(df)} lignes de "
        f"{args.taxi_type}_tripdata_{args.year:04d}-{args.month:02d}.parquet "
        f"(fichier complet ~3 M lignes, ~50 Mo, NON committé). "
        "Volume cible (échelle M2) : ~3 milliards de trajets depuis 2009, "
        "multi-Go → Spark/cloud. Horodatages TLC = heure locale NY convertie en "
        "UTC ; partition year/month dérivée de l'heure locale de pickup. "
        "Angle original attendu : fusion météo/événements/congestion pricing 2025."
    )
    if synthetic:
        notes = "DONNÉES SYNTHÉTIQUES (repli hors-ligne, non représentatives). " + notes

    man = manifest.build_manifest(
        source="nyc-taxis",
        subject_code="A",
        extracted_at_utc=args.extracted_at,
        date_from=str(dates.min().date()) if not dates.empty else "n/a",
        date_to=str(dates.max().date()) if not dates.empty else "n/a",
        partition_scheme="year/month",
        record_count=len(df),
        data_dir=raw_dir,
        known_issues_count=5,
        notes=notes,
    )
    manifest.write_manifest(man, out_base)
    kind = "SYNTHÉTIQUE" if synthetic else "réel"
    print(f"[OK] {len(df)} trajets ({kind}) -> {raw_dir}")
    print(f"     période UTC : {man['date_range']}")
    print(f"     partitions  : {sorted(p.name for p in raw_dir.glob('year=*/month=*'))}")


if __name__ == "__main__":
    main()
