#!/usr/bin/env python3
"""Référence M1 — Alt.2 · Amazon Reviews 2023 (UCSD/McAuley lab, sans clé).

Démontre un sourcing conforme au Contrat M1 → M2 sur un corpus MASSIF (571 M
d'avis, niveau AVANCÉ, NLP + recommandation) :
  - la source n'est PAS une API temps réel : ce sont des fichiers `.jsonl.gz`
    PAR CATÉGORIE, en téléchargement direct depuis le McAuley lab ;
  - on STREAME le début d'un fichier (décompression gzip incrémentale) pour
    amorcer le pipeline sans télécharger les ~94 Mo de la catégorie de test ;
  - on construit un DataFrame typé, horodatage en UTC ;
  - on écrit en Parquet partitionné year/month + échantillon + MANIFEST.

⚠ Piège n°1 (unité de temps). Le champ `timestamp` d'Amazon 2023 est en
MILLISECONDES epoch (ex. 1588687728923). Il FAUT diviser par 1000 avant
`datetime.fromtimestamp`, sinon on atterrit en l'an ~52000. Documenté partout.

⚠ Piège n°2 (fuite temporelle, à transmettre en M3). `helpful_vote` est observé
AU MOMENT DE L'EXTRACTION et s'accumule après la publication de l'avis. C'est
donc une CIBLE potentielle, jamais une feature d'entrée pour un modèle qui
prédit à l'instant de la publication. Le label de sentiment, lui, est `rating`.

⚠ Piège n°3 (recommandation). `asin` = variante produit ; `parent_asin` = produit
parent regroupant les variantes (couleur, taille…). Toute reco à l'échelle doit
agréger au niveau `parent_asin`, pas `asin`.

Échelle cible (traitée en M2) : 571 M d'avis toutes catégories. Ici on ingère le
début d'une PETITE catégorie (All_Beauty) — suffisant pour démontrer le pipeline
de bout en bout. Le chargeur HuggingFace `datasets` étant cassé sur versions
récentes, on privilégie le téléchargement direct (voir README / known_issues).

Licence : packaging du dataset sous MIT ; le TEXTE des avis reste régi par les
Amazon Customer Reviews Terms of Use. Citation obligatoire : Hou et al., ACL 2024
(« Bridging Language and Items for Retrieval and Recommendation »). Crucial M4.

Lancement :
    python ingest_amazon_reviews.py --category All_Beauty --limit 2000
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from filrouge import manifest, net, writers  # noqa: E402,F401

# net.get (retries/backoff/quotas) sert aux API JSON paginées (cf. Hacker News).
# Ici la source est un GROS fichier .gz statique : on doit le STREAMER avec
# requests.get(stream=True) pour décompresser au fil de l'eau sans tout charger
# en mémoire — d'où l'appel direct à requests plutôt qu'à net.get.

BASE_URL = (
    "https://mcauleylab.ucsd.edu/public_datasets/data/"
    "amazon_2023/raw/review_categories"
)

# Colonnes conservées (on ignore `images`, non pertinent pour sentiment/reco).
COLUMNS = [
    "rating", "title", "text", "asin", "parent_asin", "user_id",
    "timestamp", "datetime_utc", "helpful_vote", "verified_purchase",
    "year", "month",
]


def stream_reviews(category: str, limit: int, timeout: int = 60) -> pd.DataFrame:
    """Streame les `limit` premiers avis de `<category>.jsonl.gz` sans tout DL.

    Principe : requests.get(stream=True) ouvre le flux HTTP ; on enveloppe le
    flux BRUT (`resp.raw`) dans un `gzip.GzipFile` qui décompresse ligne à ligne.
    On lit `limit` enregistrements JSONL puis on ferme la connexion — on ne
    télécharge donc qu'une fraction des dizaines de Mo du fichier complet.

    Renvoie un DataFrame typé, colonnes = COLUMNS, horodatage en UTC.
    """
    url = f"{BASE_URL}/{category}.jsonl.gz"
    rows: list[dict] = []
    resp = requests.get(url, stream=True, timeout=timeout)
    try:
        resp.raise_for_status()
        # Ne pas laisser urllib3 dé-gziper : le .gz est l'entité (pas un
        # Content-Encoding de transport), c'est GzipFile qui décompresse.
        resp.raw.decode_content = False
        with gzip.GzipFile(fileobj=resp.raw) as gz:
            for i, raw_line in enumerate(gz):
                if i >= limit:
                    break
                rec = json.loads(raw_line)
                ts_ms = rec.get("timestamp")
                # ⚠ millisecondes -> secondes AVANT fromtimestamp
                dt = (
                    datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
                    if ts_ms is not None
                    else None
                )
                rows.append(
                    {
                        "rating": rec.get("rating"),          # LABEL sentiment (1..5)
                        "title": rec.get("title"),
                        "text": rec.get("text"),
                        "asin": rec.get("asin"),              # variante produit
                        "parent_asin": rec.get("parent_asin"),  # produit parent (reco)
                        "user_id": rec.get("user_id"),
                        "timestamp": ts_ms,                   # ms epoch (brut)
                        "datetime_utc": dt,
                        "helpful_vote": rec.get("helpful_vote"),  # CIBLE (s'accumule)
                        "verified_purchase": rec.get("verified_purchase"),
                        "year": dt.year if dt else None,
                        "month": dt.month if dt else None,
                    }
                )
    finally:
        resp.close()

    df = pd.DataFrame(rows, columns=COLUMNS)
    # Types explicites (contrat §2 : pas de tout-en-string, timestamp en UTC).
    if not df.empty:
        df["datetime_utc"] = pd.to_datetime(df["datetime_utc"], utc=True)
        df["rating"] = pd.to_numeric(df["rating"], errors="coerce").astype("Float64")
        for c in ("timestamp", "helpful_vote", "year", "month"):
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
        df["verified_purchase"] = df["verified_purchase"].astype("boolean")
        for c in ("title", "text", "asin", "parent_asin", "user_id"):
            df[c] = df[c].astype("string")
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", default="All_Beauty",
                    help="Catégorie McAuley (ex. All_Beauty, Books, Electronics)")
    ap.add_argument("--limit", type=int, default=2000,
                    help="Nombre d'avis streamés (démonstration, pas le lot complet)")
    ap.add_argument("--out", default=str(Path(__file__).parent / "sample_output"))
    ap.add_argument("--extracted-at", default="2026-09-15T14:03:22Z")
    args = ap.parse_args()

    out_base = Path(args.out)
    raw_dir = out_base / "raw" / "amazon-reviews"

    df = stream_reviews(args.category, args.limit)
    writers.write_parquet_partitioned(df, raw_dir, ["year", "month"])
    df.head(1000).to_parquet(out_base / "amazon-reviews_sample.parquet", index=False)

    dates = df["datetime_utc"].dropna()
    man = manifest.build_manifest(
        source="amazon-reviews",
        subject_code="Alt.2",
        extracted_at_utc=args.extracted_at,
        date_from=str(dates.min().date()) if not dates.empty else "n/a",
        date_to=str(dates.max().date()) if not dates.empty else "n/a",
        partition_scheme="year/month",
        record_count=len(df),
        data_dir=raw_dir,
        known_issues_count=6,
        notes=(
            f"Streaming direct du début de {args.category}.jsonl.gz (McAuley lab) "
            "— PAS d'API temps réel. timestamp = MILLISECONDES epoch (/1000). "
            "rating = label sentiment ; helpful_vote = cible (fuite temporelle). "
            "Reco au niveau parent_asin. Licence : packaging MIT + Amazon Customer "
            "Reviews ToU (texte) ; citer Hou et al. ACL 2024. Volume cible 571 M."
        ),
    )
    manifest.write_manifest(man, out_base)
    print(f"[OK] {len(df)} avis ({args.category}) -> {raw_dir}")
    print(f"     période : {man['date_range']}")


if __name__ == "__main__":
    main()
