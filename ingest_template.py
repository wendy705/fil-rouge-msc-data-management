#!/usr/bin/env python3
"""ingest_template.py — GABARIT que chaque équipe copie pour démarrer M1.

Copiez-le en `ingestion/ingest_<votre_source>.py` et remplissez les 3 TODO.
Le squelette impose déjà la sortie conforme au Contrat M1 → M2 : vous n'avez
qu'à écrire la partie « aller chercher les données » — le reste (Parquet
partitionné, MANIFEST, échantillon) est fourni.

Lancement :
    python ingestion/ingest_<source>.py --config config/sources.yml
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
import yaml

# rend le paquet `filrouge` importable depuis src/
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from filrouge import manifest, writers  # noqa: E402


def fetch_records(cfg: dict) -> pd.DataFrame:
    """TODO 1 — LE CŒUR DE M1 : aller chercher les données à la source.

    C'est ICI que se joue le séminaire Sourcing : consommer l'API / télécharger
    les fichiers, gérer pagination, quotas, retries (voir filrouge.net), lacunes.
    Doit renvoyer un DataFrame aux types explicites, horodatages en UTC.
    """
    raise NotImplementedError("Implémentez la récupération depuis votre source.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/sources.yml")
    ap.add_argument("--extracted-at", default=None,
                    help="Horodatage UTC ISO du lot (défaut : maintenant).")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    repo_root = Path(__file__).resolve().parents[1]

    df = fetch_records(cfg)

    # TODO 2 — déclarez vos colonnes de partition (contrat §2)
    partition_cols: list[str] = ["year", "month"]

    out_dir = repo_root / cfg["output_dir"]
    writers.write_parquet_partitioned(df, out_dir, partition_cols)
    writers.write_sample(df, repo_root, cfg["source"])

    extracted_at = args.extracted_at or _now_utc_iso()
    man = manifest.build_manifest(
        source=cfg["source"],
        subject_code=cfg["subject_code"],
        extracted_at_utc=extracted_at,
        date_from=cfg["date_from"],
        date_to=cfg["date_to"],
        partition_scheme="/".join(partition_cols),
        record_count=len(df),
        data_dir=out_dir,
        # TODO 3 — renseignez le compte de known_issues et une note utile pour M2
        known_issues_count=0,
        notes="",
    )
    manifest.write_manifest(man, repo_root)
    print(f"[OK] {len(df):,} lignes -> {out_dir}")


def _now_utc_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


if __name__ == "__main__":
    main()
