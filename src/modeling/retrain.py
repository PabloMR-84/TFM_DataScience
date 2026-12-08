"""src/modeling/retrain.py

Pipeline end-to-end de reentrenamiento y promoción Champion vs. Challenger
para SmartRebalance ZGZ:
1. Sincroniza históricos y reconstruye la capa Gold (etl.cli.run_etl_pipeline).
2. Entrena un modelo Challenger en staging (models/lgbm_candidate/).
3. Evalúa el Champion actual (models/lgbm_v1/) sobre el mismo df_test reciente.
4. Promueve el Challenger solo si mejora el MAE ponderado por encima del margen mínimo,
   archivando el Champion previo y registrando la auditoría en training_history.jsonl.
"""
from __future__ import annotations

import argparse
import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from etl.cli import run_etl_pipeline
from modeling.features import (
    FREQ_MINUTES,
    HORIZONS_HOURS,
    add_multihorizon_targets,
    align_tree_features,
    build_feature_matrix,
    get_features_for_horizon,
    get_saturation_alert_threshold,
    prepare_observed_base,
)
from modeling.train import (
    HISTORY_FILENAME,
    evaluate_predictions,
    temporal_split_with_embargo,
    train_and_save_models,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)

ROOT_DIR: Path = Path(__file__).resolve().parents[2]
DEFAULT_GOLD_DIR: Path = ROOT_DIR / "data" / "gold"
DEFAULT_PROD_DIR: Path = ROOT_DIR / "models" / "lgbm_v1"
DEFAULT_CANDIDATE_DIR: Path = ROOT_DIR / "models" / "lgbm_candidate"
DEFAULT_ARCHIVE_DIR: Path = ROOT_DIR / "models" / "archive"

# Prioridad operativa por horizonte (+1h y +2h concentran las decisiones tácticas)
HORIZON_WEIGHTS: dict[int, float] = {1: 0.50, 2: 0.35, 3: 0.15}
DEFAULT_MIN_IMPROVEMENT: float = 0.0005


def _clear_directory_files(target_dir: Path) -> None:
    """Elimina los ficheros internos sin borrar la carpeta raíz (evita WinError 5 en Drive)."""
    if not target_dir.exists():
        return
    for item in target_dir.iterdir():
        if item.is_file() or item.is_symlink():
            item.unlink()
        elif item.is_dir():
            _clear_directory_files(item)
            try:
                item.rmdir()
            except OSError:
                pass


def _build_test_split(
    gold_dir: Path,
    horizons: list[int] = HORIZONS_HOURS,
) -> pd.DataFrame:
    """Reconstruye de forma determinista el mismo df_test que usa train_and_save_models."""
    df_gold = pd.read_parquet(gold_dir / "df_gold.parquet")
    df_stations = pd.read_parquet(gold_dir / "dim_stations.parquet")
    df_calendar = pd.read_parquet(gold_dir / "dim_calendar.parquet")

    df_obs = prepare_observed_base(df_gold, df_stations)
    df_targets = add_multihorizon_targets(
        df_obs,
        horizons=horizons,
        tolerance_minutes=FREQ_MINUTES,
    )
    df_features = build_feature_matrix(df_targets, horizons=horizons, df_cal=df_calendar)
    _, _, df_test = temporal_split_with_embargo(
        df_features,
        horizons=horizons,
        target_tolerance_minutes=FREQ_MINUTES,
    )
    return df_test


def _evaluate_existing_champion(
    prod_dir: Path,
    df_test: pd.DataFrame,
    horizons: list[int] = HORIZONS_HOURS,
) -> dict[str, dict[str, float]] | None:
    """Evalúa los artefactos del Champion actual sobre el nuevo df_test.

    Devuelve None si aún no existen binarios .joblib en prod_dir.
    """
    metadata_path = prod_dir / "metadata.json"
    required_models = [prod_dir / f"lgbm_{h}h.joblib" for h in horizons]

    if not metadata_path.exists() or not all(p.exists() for p in required_models):
        logger.warning(
            "No se encontraron todos los artefactos del Champion en %s. "
            "El Challenger se promoverá como Champion inicial.",
            prod_dir,
        )
        return None

    with metadata_path.open("r", encoding="utf-8") as f:
        champ_meta = json.load(f)

    station_categories = champ_meta.get("station_categories")
    saved_thresholds = (
        champ_meta.get("occupancy_thresholds", {}).get("saturation_alert_by_horizon", {})
    )

    champion_test_metrics: dict[str, dict[str, float]] = {}
    for h in horizons:
        model = joblib.load(prod_dir / f"lgbm_{h}h.joblib")
        feat_cols = get_features_for_horizon(h)
        X_te, _ = align_tree_features(df_test, feat_cols, station_categories)
        y_te = df_test[f"target_occ_{h}h"]

        pred_te = model.predict(X_te)
        alert_th = float(saved_thresholds.get(f"{h}h", get_saturation_alert_threshold(h)))
        champion_test_metrics[f"{h}h"] = evaluate_predictions(
            y_te, pred_te, pred_high_threshold=alert_th
        )

    return champion_test_metrics


def _weighted_mae(
    test_metrics_by_horizon: dict[str, dict[str, float]],
    weights: dict[int, float] = HORIZON_WEIGHTS,
) -> float:
    return sum(weights[h] * float(test_metrics_by_horizon[f"{h}h"]["mae"]) for h in weights)


def _archive_and_promote(
    prod_dir: Path,
    candidate_dir: Path,
    archive_dir: Path,
    enriched_metadata: dict[str, Any],
    horizons: list[int] = HORIZONS_HOURS,
) -> Path | None:
    """Respalda el Champion actual en archive/ y copia los binarios y metadata del Challenger."""
    prod_dir.mkdir(parents=True, exist_ok=True)
    backup_dir: Path | None = None

    existing_files = [
        p
        for p in [prod_dir / "metadata.json", *(prod_dir / f"lgbm_{h}h.joblib" for h in horizons)]
        if p.exists()
    ]
    if existing_files:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_dir = archive_dir / f"lgbm_v1_{stamp}"
        backup_dir.mkdir(parents=True, exist_ok=True)
        for src_file in existing_files:
            shutil.copy2(src_file, backup_dir / src_file.name)
        logger.info("[BACKUP] Champion anterior archivado en: %s", backup_dir)

    for h in horizons:
        filename = f"lgbm_{h}h.joblib"
        shutil.copy2(candidate_dir / filename, prod_dir / filename)

    with (prod_dir / "metadata.json").open("w", encoding="utf-8") as f:
        json.dump(enriched_metadata, f, indent=2, ensure_ascii=False)

    return backup_dir


def _append_audit_history(
    prod_dir: Path,
    challenger_metadata: dict[str, Any],
    promotion_summary: dict[str, Any],
) -> Path:
    """Añade el intento (promovido o rechazado) al training_history.jsonl de producción."""
    prod_dir.mkdir(parents=True, exist_ok=True)
    history_path = prod_dir / HISTORY_FILENAME

    entry = {
        "run_id": challenger_metadata.get("run_id"),
        "trained_at_utc": challenger_metadata.get("trained_at_utc"),
        "model_family": challenger_metadata.get("model_family"),
        "total_duration_sec": challenger_metadata.get("total_duration_sec"),
        "gold_dir": challenger_metadata.get("gold_dir"),
        "data_sha256": challenger_metadata.get("data_sha256"),
        "dataset_summary": challenger_metadata.get("dataset_summary"),
        "occupancy_thresholds": challenger_metadata.get("occupancy_thresholds"),
        "metrics": challenger_metadata.get("metrics"),
        "promotion": promotion_summary,
    }
    with history_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    return history_path


def run_retrain_and_promote(
    gold_dir: Path = DEFAULT_GOLD_DIR,
    prod_dir: Path = DEFAULT_PROD_DIR,
    candidate_dir: Path = DEFAULT_CANDIDATE_DIR,
    archive_dir: Path = DEFAULT_ARCHIVE_DIR,
    horizons: list[int] = HORIZONS_HOURS,
    min_improvement: float = DEFAULT_MIN_IMPROVEMENT,
    skip_etl: bool = False,
    skip_sync: bool = False,
    refresh_apis: bool = False,
    remote_branch: str = "origin/main",
    keep_candidate: bool = False,
) -> dict[str, Any]:
    """Ejecuta ETL -> entrenamiento Challenger -> evaluación Champion -> promoción condicional."""
    # 1. Construcción automática de la capa Gold (sin lanzar main_BBDD manualmente)
    if not skip_etl:
        logger.info(
            "Paso 1/4: Reconstruyendo capa Gold (sync_github=%s, refresh_apis=%s)...",
            not skip_sync,
            refresh_apis,
        )
        run_etl_pipeline(
            auto_confirm=True,
            force_download=refresh_apis,
            sync_github=not skip_sync,
            remote_branch=remote_branch,
            rebuild_routing_matrix=False,
            force_download_graph=False,
        )
    else:
        logger.info("Paso 1/4: ETL omitido (--skip-etl). Usando capa Gold actual en %s.", gold_dir)

    # 2. Entrenamiento del Challenger en carpeta aislada
    logger.info("Paso 2/4: Entrenando Challenger en %s...", candidate_dir)
    candidate_dir.mkdir(parents=True, exist_ok=True)
    _clear_directory_files(candidate_dir)

    challenger_meta = train_and_save_models(
        gold_dir=gold_dir,
        output_dir=candidate_dir,
        horizons=horizons,
    )
    challenger_test = {f"{h}h": challenger_meta["metrics"][f"{h}h"]["test"] for h in horizons}
    chall_wmae = _weighted_mae(challenger_test)

    # 3. Evaluación del Champion actual sobre el mismo df_test reciente
    logger.info("Paso 3/4: Evaluando Champion actual sobre el mismo df_test...")
    df_test = _build_test_split(gold_dir=gold_dir, horizons=horizons)
    champion_test = _evaluate_existing_champion(
        prod_dir=prod_dir, df_test=df_test, horizons=horizons
    )

    if champion_test is None:
        decision = "INITIAL_CHAMPION"
        promoted = True
        champ_wmae = None
        improvement = None
    else:
        champ_wmae = _weighted_mae(champion_test)
        improvement = champ_wmae - chall_wmae
        promoted = improvement >= min_improvement
        decision = "PROMOTED" if promoted else "REJECTED"

    # Resumen comparativo por consola
    print("\n" + "=" * 74)
    print("COMPARATIVA CHAMPION VS. CHALLENGER (MISMO df_test RECIENTE)")
    print("=" * 74)
    for h in horizons:
        key = f"{h}h"
        c_mae = challenger_test[key]["mae"]
        c_f1 = challenger_test[key]["f1_full"]
        if champion_test is not None:
            p_mae = champion_test[key]["mae"]
            p_f1 = champion_test[key]["f1_full"]
            print(
                f"  +{h}h | Champion MAE={p_mae:.4f} (F1 Sat={p_f1:.4f}) "
                f"vs. Challenger MAE={c_mae:.4f} (F1 Sat={c_f1:.4f}) "
                f"| Delta MAE={p_mae - c_mae:+.4f}"
            )
        else:
            print(f"  +{h}h | Challenger MAE={c_mae:.4f} (F1 Sat={c_f1:.4f}) [Sin Champion previo]")

    if champ_wmae is not None and improvement is not None:
        print("-" * 74)
        print(
            f"  MAE Ponderado | Champion={champ_wmae:.5f} | Challenger={chall_wmae:.5f} "
            f"| Mejora={improvement:+.5f} (umbral>={min_improvement:.5f})"
        )
    print(f"  VEREDICTO     | {decision}")
    print("=" * 74 + "\n")

    promotion_summary: dict[str, Any] = {
        "decision": decision,
        "promoted": promoted,
        "criterion": "weighted_test_mae",
        "horizon_weights": {f"{k}h": v for k, v in HORIZON_WEIGHTS.items()},
        "min_improvement": min_improvement,
        "champion_weighted_mae": round(champ_wmae, 5) if champ_wmae is not None else None,
        "challenger_weighted_mae": round(chall_wmae, 5),
        "improvement": round(improvement, 5) if improvement is not None else None,
        "champion_test_metrics_same_split": champion_test,
    }

    # 4. Promoción condicional + auditoría persistente
    if promoted:
        challenger_meta["alias"] = "champion"
        challenger_meta["promotion"] = promotion_summary
        _archive_and_promote(
            prod_dir=prod_dir,
            candidate_dir=candidate_dir,
            archive_dir=archive_dir,
            enriched_metadata=challenger_meta,
            horizons=horizons,
        )
        logger.info("[OK] Challenger promovido a producción en %s.", prod_dir)
    else:
        logger.info(
            "[OK] Champion conservado en %s. El Challenger no superó el umbral de mejora.",
            prod_dir,
        )

    history_path = _append_audit_history(
        prod_dir=prod_dir,
        challenger_metadata=challenger_meta,
        promotion_summary=promotion_summary,
    )
    logger.info("Auditoría registrada en %s.", history_path)

    if not keep_candidate and candidate_dir.exists():
        _clear_directory_files(candidate_dir)

    return promotion_summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Reentrena el modelo LightGBM desde Gold y aplica promoción Champion vs. Challenger."
    )
    parser.add_argument("--gold-dir", type=Path, default=DEFAULT_GOLD_DIR)
    parser.add_argument("--prod-dir", type=Path, default=DEFAULT_PROD_DIR)
    parser.add_argument("--candidate-dir", type=Path, default=DEFAULT_CANDIDATE_DIR)
    parser.add_argument("--archive-dir", type=Path, default=DEFAULT_ARCHIVE_DIR)
    parser.add_argument(
        "--min-improvement",
        type=float,
        default=DEFAULT_MIN_IMPROVEMENT,
        help="Mejora mínima en MAE ponderado para promover el Challenger (por defecto: 0.0005).",
    )
    parser.add_argument(
        "--skip-etl",
        action="store_true",
        help="Omite la reconstrucción de Silver/Gold y usa la capa Gold actual.",
    )
    parser.add_argument(
        "--skip-sync",
        action="store_true",
        help="Omite la sincronización de históricos Parquet desde GitHub.",
    )
    parser.add_argument(
        "--refresh-apis",
        action="store_true",
        help="Fuerza la descarga de las APIs estáticas en lugar de usar la caché local.",
    )
    parser.add_argument("--remote-branch", type=str, default="origin/main")
    parser.add_argument(
        "--keep-candidate",
        action="store_true",
        help="Conserva la carpeta models/lgbm_candidate/ tras finalizar para inspección.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_retrain_and_promote(
        gold_dir=args.gold_dir,
        prod_dir=args.prod_dir,
        candidate_dir=args.candidate_dir,
        archive_dir=args.archive_dir,
        min_improvement=args.min_improvement,
        skip_etl=args.skip_etl,
        skip_sync=args.skip_sync,
        refresh_apis=args.refresh_apis,
        remote_branch=args.remote_branch,
        keep_candidate=args.keep_candidate,
    )


if __name__ == "__main__":
    main()