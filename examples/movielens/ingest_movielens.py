#!/usr/bin/env python3
"""Référence M1 — Sujet Alt.1 · MovieLens 32M + TMDB (pour une équipe RECOMMANDATION).

Démontre un sourcing conforme au Contrat M1 → M2 :
  - télécharge une archive GroupLens (zip), la dézippe, lit ratings.csv + movies.csv ;
  - joint le `title`/`genres`, horodatage en UTC, dérive year/month de la note ;
  - écrit en Parquet partitionné year/month + échantillon + MANIFEST.

⚠ Piège pédagogique n°1 (LICENCE — crucial pour M4) : MovieLens est diffusé sous
une licence **strictement non commerciale**. Le pipeline et les modèles dérivés
peuvent servir en recherche/enseignement, mais **aucun déploiement public
commercial** n'est autorisé. On le documente dès l'ingestion (known_issues + README).

⚠ Piège pédagogique n°2 (« big data » = coût de CALCUL, pas volume) : 239 Mo tiennent
sur un laptop. La justification « passage à l'échelle » n'est PAS la volumétrie mais
le COÛT DE CALCUL d'un ALS (filtrage collaboratif) sur 32 M notes × milliers de
films — la factorisation matricielle explose côté mémoire/itérations. On l'assume
honnêtement (voir README).

Jeu CIBLE (échelle M2) : ml-32m.zip (~239 Mo, 32 M notes).
Jeu de DÉMO (ce script, exécuté ici) : ml-latest-small.zip (~1 Mo, ~100 K notes).

Enrichissement TMDB : chemin de code présent (`enrich_with_tmdb`) mais **non exécuté
ici** — nécessite une clé gratuite dans la variable d'environnement TMDB_API_KEY.

Lancement :
    python ingest_movielens.py
    python ingest_movielens.py --variant target      # vise ml-32m (~239 Mo)
"""
from __future__ import annotations

import argparse
import io
import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from filrouge import manifest, net, writers  # noqa: E402

# Deux variantes du même jeu : la démo légère (exécutée ici) et la cible (échelle M2).
DATASETS = {
    "small": "https://files.grouplens.org/datasets/movielens/ml-latest-small.zip",
    "target": "https://files.grouplens.org/datasets/movielens/ml-32m.zip",
}
TMDB_API = "https://api.themoviedb.org/3"


def download_and_read(url: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Télécharge l'archive zip GroupLens et lit ratings/movies/links en mémoire.

    Un seul GET (net.get gère retries + backoff), dézippage via zipfile depuis un
    buffer mémoire (pas d'écriture du zip brut sur disque). Renvoie
    (ratings, movies, links).
    """
    content = net.get(url, timeout=120).content
    zf = zipfile.ZipFile(io.BytesIO(content))

    def _read(basename: str) -> pd.DataFrame:
        # Les archives GroupLens rangent les CSV sous un dossier (ex. ml-latest-small/).
        member = next(m for m in zf.namelist() if m.endswith(basename))
        return pd.read_csv(zf.open(member))

    return _read("ratings.csv"), _read("movies.csv"), _read("links.csv")


def build_ratings_frame(ratings: pd.DataFrame, movies: pd.DataFrame) -> pd.DataFrame:
    """Joint le titre/les genres, convertit le timestamp en UTC, dérive year/month.

    `timestamp` est un epoch UTC (secondes). On le garde (`timestamp_unix`) ET on
    dérive `datetime_utc` : la date de la note est la clé de partition ET la seule
    référence propre pour un split temporel train/test en M3.
    """
    df = ratings.merge(movies[["movieId", "title", "genres"]], on="movieId", how="left")
    dt = pd.to_datetime(df["timestamp"], unit="s", utc=True)
    df = df.assign(
        timestamp_unix=df["timestamp"].astype("int64"),
        datetime_utc=dt,
        year=dt.dt.year,
        month=dt.dt.month,
    ).drop(columns=["timestamp"])

    # Types explicites (contrat §2) — pas de tout-en-string.
    df["userId"] = df["userId"].astype("int64")
    df["movieId"] = df["movieId"].astype("int64")
    df["rating"] = df["rating"].astype("float64")  # échelle 0.5 → 5.0 (demi-étoiles)
    df["title"] = df["title"].astype("string")
    df["genres"] = df["genres"].astype("string")   # genres séparés par « | »
    for c in ("year", "month"):
        df[c] = df[c].astype("int64")

    # Ordre de colonnes stable et lisible pour l'aval.
    return df[
        [
            "userId", "movieId", "rating", "timestamp_unix", "datetime_utc",
            "title", "genres", "year", "month",
        ]
    ]


def enrich_with_tmdb(df: pd.DataFrame, links: pd.DataFrame) -> pd.DataFrame:
    """Enrichit chaque film via l'API TMDB (métadonnées : date de sortie, langue…).

    ⚠ NON EXÉCUTÉ ICI — nécessite une clé gratuite dans l'env TMDB_API_KEY.
    Les identifiants TMDB proviennent de links.csv (`tmdbId`). Le code est fourni
    pour montrer le chemin d'enrichissement ; il n'est appelé que si la clé existe.

    Discipline quota : une requête par film DISTINCT (pas par note), limiteur de
    débit pour rester poli avec l'API TMDB (~50 req/s toléré, on reste conservateur).
    """
    api_key = os.environ.get("TMDB_API_KEY")
    if not api_key:
        # Chemin nominal en test : pas de clé → on n'enrichit pas, on le signale.
        print("[SKIP] enrichissement TMDB non exécuté — TMDB_API_KEY absente.")
        return df

    limiter = net.RateLimiter(per_minute=2400)  # ~40 req/s, marge de sécurité
    tmdb_by_movie = links.dropna(subset=["tmdbId"]).set_index("movieId")["tmdbId"]
    meta: list[dict] = []
    for movie_id in df["movieId"].unique():
        tmdb_id = tmdb_by_movie.get(movie_id)
        if pd.isna(tmdb_id):
            continue
        payload = net.get_json(
            f"{TMDB_API}/movie/{int(tmdb_id)}",
            params={"api_key": api_key},
            limiter=limiter,
        )
        meta.append(
            {
                "movieId": movie_id,
                "tmdb_release_date": payload.get("release_date"),
                "tmdb_original_language": payload.get("original_language"),
                "tmdb_vote_average": payload.get("vote_average"),
                "tmdb_popularity": payload.get("popularity"),
                "tmdb_runtime": payload.get("runtime"),
            }
        )
    return df.merge(pd.DataFrame(meta), on="movieId", how="left")


def synthetic_frame() -> pd.DataFrame:
    """Échantillon SYNTHÉTIQUE de secours, clairement étiqueté.

    Utilisé UNIQUEMENT si le téléchargement GroupLens échoue (réseau coupé). Permet
    de produire une sortie de forme correcte sans jamais prétendre à des données
    réelles — le MANIFEST le signale explicitement.
    """
    base = datetime(2018, 9, 1, tzinfo=timezone.utc)
    rows = []
    titles = {
        1: ("Toy Story (1995)", "Adventure|Animation|Children|Comedy|Fantasy"),
        296: ("Pulp Fiction (1994)", "Comedy|Crime|Drama|Thriller"),
        318: ("Shawshank Redemption, The (1994)", "Crime|Drama"),
    }
    for i in range(30):
        movie_id = [1, 296, 318][i % 3]
        title, genres = titles[movie_id]
        ts = int(base.timestamp()) + i * 86_400
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        rows.append(
            {
                "userId": 1 + (i % 5),
                "movieId": movie_id,
                "rating": [3.0, 4.0, 4.5, 5.0][i % 4],
                "timestamp_unix": ts,
                "datetime_utc": dt,
                "title": title,
                "genres": genres,
                "year": dt.year,
                "month": dt.month,
            }
        )
    df = pd.DataFrame(rows)
    df["datetime_utc"] = pd.to_datetime(df["datetime_utc"], utc=True)
    df["title"] = df["title"].astype("string")
    df["genres"] = df["genres"].astype("string")
    return df


def main() -> None:
    ap = argparse.ArgumentParser(description="Ingestion MovieLens (démo ml-latest-small).")
    ap.add_argument("--variant", choices=["small", "target"], default="small",
                    help="small = ml-latest-small (~1 Mo, défaut) ; target = ml-32m (~239 Mo).")
    ap.add_argument("--out", default=str(Path(__file__).parent / "sample_output"))
    ap.add_argument("--extracted-at", default="2026-09-15T14:03:22Z")
    ap.add_argument("--sample-rows", type=int, default=1000)
    args = ap.parse_args()

    out_base = Path(args.out)
    raw_dir = out_base / "raw" / "movielens"
    url = DATASETS[args.variant]

    synthetic = False
    try:
        ratings, movies, links = download_and_read(url)
        df = build_ratings_frame(ratings, movies)
        df = enrich_with_tmdb(df, links)  # no-op sans TMDB_API_KEY (signalé)
    except Exception as exc:  # échec réseau -> secours synthétique, jamais de faux succès
        print(f"[WARN] téléchargement/lecture échoué ({type(exc).__name__}: {exc}).")
        print("[WARN] bascule sur un échantillon SYNTHÉTIQUE (étiqueté dans le MANIFEST).")
        df = synthetic_frame()
        synthetic = True

    writers.write_parquet_partitioned(df, raw_dir, ["year", "month"])
    df.head(args.sample_rows).to_parquet(out_base / "movielens_sample.parquet", index=False)

    dates = df["datetime_utc"].dropna()
    notes = (
        "DÉMO ml-latest-small (~100 K notes). CIBLE échelle M2 = ml-32m (~32 M notes, "
        "~239 Mo). Licence NON COMMERCIALE (pas de déploiement public commercial). "
        "Enrichissement TMDB : chemin de code présent, NON exécuté ici (TMDB_API_KEY "
        "absente). 'big data' = coût de calcul ALS, pas volumétrie."
    )
    if synthetic:
        notes = "⚠ ÉCHANTILLON SYNTHÉTIQUE (téléchargement GroupLens indisponible). " + notes

    man = manifest.build_manifest(
        source="movielens",
        subject_code="Alt.1",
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
    kind = "SYNTHÉTIQUE" if synthetic else f"réel ({args.variant})"
    print(f"[OK] {len(df)} notes [{kind}] -> {raw_dir}")
    print(f"     période : {man['date_range']}")


if __name__ == "__main__":
    main()
