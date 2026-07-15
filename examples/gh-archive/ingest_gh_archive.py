#!/usr/bin/env python3
"""Référence M1 — Sujet D · GH Archive (fichiers JSON gzip horaires, sans auth).

Démontre un sourcing conforme au Contrat M1 → M2 :
  - télécharge des fichiers HORAIRES publics en HTTP (URLs prévisibles, sans clé) ;
  - décompresse le gzip, parse le JSON *newline-delimited* (un événement par ligne) ;
  - aplatit les clés utiles vers un DataFrame typé, horodatage déjà en UTC ;
  - écrit en Parquet partitionné year/month/day + échantillon + MANIFEST.

Source : https://data.gharchive.org/AAAA-MM-JJ-H.json.gz
  ⚠ `H` = heure 0..23 SANS zéro initial (ex. `2024-01-15-3.json.gz`, pas `-03`).
  Chaque fichier ≈ 100–300 k événements GitHub publics (Push, PR, Issues, Watch…).

Trois VIGILANCES pédagogiques à transmettre à M2/M3 (voir known_issues.md) :
  1. Discipline COÛT BigQuery pour l'historique complet : dataset public
     `githubarchive`, tables partitionnées par JOUR, projection de colonnes,
     JAMAIS `SELECT *` (voir README). Ici on ingère des fichiers horaires — pas
     de coût, mais on documente la discipline attendue à l'échelle.
  2. Fichiers horaires parfois MANQUANTS : un 404 / une absence ne doit PAS
     planter le run (log + skip) — géré dans `fetch_hour`.
  3. Fort DÉSÉQUILIBRE DE CLASSES : `PushEvent` domine (~2/3 des événements),
     les types intéressants (WatchEvent, IssuesEvent…) sont minoritaires
     → à gérer en M3 (rééchantillonnage / pondération).

Piège temporel jumeau du sujet Hacker News : pour la tâche « prévision de la
croissance des étoiles », le nombre d'étoiles s'ACCUMULE via les futurs
WatchEvent. Compter des étoiles postérieures à l'instant de prédiction = fuite.
Le split train/test doit se faire PAR DATE (`created_at`). Documenté dès l'ingestion.

Licence : événements GitHub publics — usage libre.

Lancement :
    python ingest_gh_archive.py --date 2024-01-15 --hours 15 --max-events 5000
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from filrouge import manifest, net, writers  # noqa: E402

BASE_URL = "https://data.gharchive.org"


def _hour_url(date: str, hour: int) -> str:
    """URL du fichier horaire. ⚠ Heure SANS zéro initial (0..23)."""
    return f"{BASE_URL}/{date}-{hour}.json.gz"


def _flatten(ev: dict) -> dict:
    """Aplatit un événement GH vers les colonnes utiles du contrat.

    On ne garde qu'un sous-ensemble déclaré (le JSON brut imbriqué reste énorme
    et hétérogène). `action` et `pr_merged` sont NULLABLES : ils n'existent que
    pour certains types d'événements (piège d'hétérogénéité, cf. known_issues).
    """
    payload = ev.get("payload") or {}
    pull_request = payload.get("pull_request") or {}
    actor = ev.get("actor") or {}
    repo = ev.get("repo") or {}
    return {
        "id": ev.get("id"),                       # identifiant d'événement (chaîne numérique)
        "type": ev.get("type"),                   # PushEvent / WatchEvent / PullRequestEvent…
        "actor_login": actor.get("login"),        # actor.login
        "repo_name": repo.get("name"),            # repo.name ("org/dépôt")
        "created_at": ev.get("created_at"),       # déjà en UTC, format ...Z
        "action": payload.get("action"),          # payload.action (PR/Issues/… ; sinon null)
        "pr_merged": pull_request.get("merged"),  # payload.pull_request.merged (PR uniquement)
    }


def fetch_hour(date: str, hour: int, max_events: int) -> list[dict]:
    """Télécharge UN fichier horaire, décompresse, parse le JSONL, aplatit.

    Renvoie au plus `max_events` dicts. En cas d'absence du fichier (404) ou
    d'indisponibilité après retries, journalise et renvoie `[]` — le run
    NE PLANTE PAS (point pédagogique : les lacunes horaires sont normales).
    """
    url = _hour_url(date, hour)
    try:
        # net.get gère retries + backoff (429/5xx/réseau). Un 404 finit aussi ici
        # en RuntimeError après épuisement des tentatives → traité comme lacune.
        resp = net.get(url)
    except RuntimeError as exc:
        print(f"[SKIP] {url} indisponible ({exc}) — lacune horaire, on continue")
        return []

    raw = gzip.decompress(resp.content)
    rows: list[dict] = []
    for line in raw.split(b"\n"):
        if not line.strip():
            continue
        rows.append(_flatten(json.loads(line)))
        if len(rows) >= max_events:
            break  # empreinte committée petite : on plafonne (démonstration)
    print(f"[OK]   {url} -> {len(rows)} événements (plafond {max_events})")
    return rows


def build_dataframe(rows: list[dict]) -> pd.DataFrame:
    """Construit un DataFrame typé + dérive les clés de partition year/month/day."""
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    # created_at est déjà UTC (suffixe Z) : parsing strict.
    df["created_at"] = pd.to_datetime(
        df["created_at"], utc=True, format="%Y-%m-%dT%H:%M:%SZ"
    )
    df["year"] = df["created_at"].dt.year
    df["month"] = df["created_at"].dt.month
    df["day"] = df["created_at"].dt.day
    # types explicites (contrat §2) — pas de tout-en-string.
    for c in ("id", "type", "actor_login", "repo_name", "action"):
        df[c] = df[c].astype("string")
    df["pr_merged"] = df["pr_merged"].astype("boolean")  # nullable
    for c in ("year", "month", "day"):
        df[c] = df[c].astype("int64")
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2024-01-15", help="jour AAAA-MM-JJ")
    ap.add_argument(
        "--hours", default="15",
        help="heures 0..23 séparées par des virgules (ex. '0,1,2')",
    )
    ap.add_argument(
        "--max-events", type=int, default=5000,
        help="plafond d'événements écrits (empreinte committée petite)",
    )
    ap.add_argument("--out", default=str(Path(__file__).parent / "sample_output"))
    ap.add_argument("--extracted-at", default="2026-09-15T14:03:22Z")
    args = ap.parse_args()

    out_base = Path(args.out)
    raw_dir = out_base / "raw" / "gh-archive"

    hours = [int(h) for h in args.hours.split(",") if h.strip() != ""]
    rows: list[dict] = []
    for h in hours:
        rows.extend(fetch_hour(args.date, h, args.max_events - len(rows)))
        if len(rows) >= args.max_events:
            break

    df = build_dataframe(rows)
    writers.write_parquet_partitioned(df, raw_dir, ["year", "month", "day"])
    df.head(1000).to_parquet(out_base / "gh-archive_sample.parquet", index=False)

    dates = df["created_at"].dropna() if not df.empty else pd.Series([], dtype="object")
    man = manifest.build_manifest(
        source="gh-archive",
        subject_code="D",
        extracted_at_utc=args.extracted_at,
        date_from=str(dates.min().date()) if not dates.empty else "n/a",
        date_to=str(dates.max().date()) if not dates.empty else "n/a",
        partition_scheme="year/month/day",
        record_count=len(df),
        data_dir=raw_dir,
        known_issues_count=6,
        notes="Fichiers horaires publics (data.gharchive.org). Démo : "
              f"{len(df)} premiers événements écrits. Volume cible ~107 M evts/mois "
              "(~14,6 Go gz), ~3,1 Md cumulés → historique via BigQuery "
              "`githubarchive` (partition JOUR, jamais SELECT *). Déséquilibre de "
              "classes fort (PushEvent domine). Étoiles = cible cumulative (fuite "
              "temporelle) → split par created_at.",
    )
    manifest.write_manifest(man, out_base)
    print(f"[OK] {len(df)} événements -> {raw_dir}")
    print(f"     période : {man['date_range']}")


if __name__ == "__main__":
    main()
