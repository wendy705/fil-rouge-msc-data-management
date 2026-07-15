#!/usr/bin/env python3
"""Référence M1 — Sujet C · Hacker News (API Firebase, sans clé).

Démontre un sourcing conforme au Contrat M1 → M2 :
  - consomme l'API Firebase officielle (sans clé, sans limite de débit, MIT) ;
  - construit un DataFrame typé, horodatage en UTC ;
  - écrit en Parquet partitionné year/month + échantillon + MANIFEST.

⚠ Piège pédagogique central (à transmettre en M3) : le `score` et `descendants`
sont observés AU MOMENT DE L'EXTRACTION et s'accumulent dans le temps. Ils sont
donc une CIBLE, jamais une feature d'entrée. La séparation train/test devra se
faire PAR DATE de publication (`time`). On le documente dès l'ingestion.

Amorçage de l'historique complet (~48 M items) : via le dataset public BigQuery
`bigquery-public-data.hacker_news` (voir README). Ici on ingère le flux récent
via l'API — suffisant pour démontrer le pipeline de bout en bout.

Lancement :
    python ingest_hn.py --limit 60
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from filrouge import manifest, net, writers  # noqa: E402

API = "https://hacker-news.firebaseio.com/v0"


def fetch_recent_stories(limit: int) -> pd.DataFrame:
    """Récupère les `limit` dernières 'top stories' et leurs métadonnées.

    Un appel liste (topstories) + un appel par item. En sourcing réel on
    paginerait par plage d'id via maxitem ; ici on prend la liste top pour un
    échantillon représentatif et rapide.
    """
    ids = net.get_json(f"{API}/topstories.json")[:limit]
    rows: list[dict] = []
    for item_id in ids:
        item = net.get_json(f"{API}/item/{item_id}.json")
        if not item or item.get("type") != "story":
            continue
        ts = item.get("time")
        dt = datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None
        rows.append(
            {
                "id": item.get("id"),
                "type": item.get("type"),
                "by": item.get("by"),
                "time_unix": ts,
                "datetime_utc": dt,
                "title": item.get("title"),
                "url": item.get("url"),
                "score": item.get("score"),          # CIBLE (observée à l'extraction)
                "descendants": item.get("descendants"),  # CIBLE (nb de commentaires)
                "year": dt.year if dt else None,
                "month": dt.month if dt else None,
            }
        )
    df = pd.DataFrame(rows)
    # types explicites (contrat §2)
    if not df.empty:
        df["datetime_utc"] = pd.to_datetime(df["datetime_utc"], utc=True)
        for c in ("id", "time_unix", "score", "descendants", "year", "month"):
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=60)
    ap.add_argument("--out", default=str(Path(__file__).parent / "sample_output"))
    ap.add_argument("--extracted-at", default=None)
    args = ap.parse_args()

    out_base = Path(args.out)
    raw_dir = out_base / "raw" / "hacker-news"

    df = fetch_recent_stories(args.limit)
    writers.write_parquet_partitioned(df, raw_dir, ["year", "month"])
    df.head(1000).to_parquet(out_base / "hacker-news_sample.parquet", index=False)

    dates = df["datetime_utc"].dropna()
    extracted_at = args.extracted_at or datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    man = manifest.build_manifest(
        source="hacker-news",
        subject_code="C",
        extracted_at_utc=extracted_at,
        date_from=str(dates.min().date()) if not dates.empty else "n/a",
        date_to=str(dates.max().date()) if not dates.empty else "n/a",
        partition_scheme="year/month",
        record_count=len(df),
        data_dir=raw_dir,
        known_issues_count=2,
        notes="Flux récent via API Firebase. Historique complet -> BigQuery "
              "hacker_news. score/descendants = cibles (fuite temporelle).",
    )
    manifest.write_manifest(man, out_base)
    print(f"[OK] {len(df)} items -> {raw_dir}")
    print(f"     période : {man['date_range']}")


if __name__ == "__main__":
    main()
