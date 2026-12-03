"""
src/orchestration/dispatch.py
-----------------------------
Orquestador operativo end-to-end (v1 — despacho de flota en bloque)
para SmartRebalance ZGZ.

Encadena de forma programática o vía CLI:
  1. (Opcional) Limpieza de --output-dir (--clean-output) para empezar desde cero.
  2. (Opcional) ETL rápido: sincroniza data/raw/historical/ y regenera data/gold/
     reutilizando caché local de APIs y de dim_station_distances.parquet.
  3. (Opcional) Inferencia batch LightGBM (72h por defecto para criticidad causal).
  4. Resolución automática del estado de flota (depot vs. fleet_state.json) y
     calendario de turnos continuos de 8 horas (sin turnos partidos).
  5. Agente LLM (o --tau-mode manual) + política en cascada + OR-Tools CVRPPD.
  6. Registro acumulativo de trazabilidad en fleet_history.jsonl.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from etl.cli import run_etl_pipeline
from modeling.predict import run_batch_inference
from routing.cli import run_single_cycle
from routing.config import (
    DEFAULT_DIM_STATIONS_PATH,
    DEFAULT_DISTANCES_PATH,
    DEFAULT_GRAPH_PATH,
    DEFAULT_PREDICTIONS_PATH,
    GOLD_DIR,
    MAX_ROUTE_DURATION_MIN,
    ROOT_DIR,
    ROUTES_OUTPUT_DIR,
    SOLVER_TIME_LIMIT_SEC,
)
from routing.demand import DEFAULT_METADATA_PATH
from routing.schemas import RoutePlan

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def clean_output_directory(output_dir: Path, auto_confirm: bool = False) -> None:
    """Vacía los archivos dentro de output_dir evitando bloqueos de carpeta en Windows/Drive."""
    is_prod_dir = output_dir.resolve() == ROUTES_OUTPUT_DIR.resolve()
    if is_prod_dir and not auto_confirm:
        print(
            f"\n[AVISO] Vas a ELIMINAR todas las rutas y el fleet_state.json "
            f"de producción en '{output_dir}'."
        )
        resp = input("¿Deseas continuar y vaciar la carpeta? [s/N]: ").strip().lower()
        if resp not in {"s", "si", "sí", "y", "yes"}:
            print("[CANCELADO] Operación cancelada por el usuario.")
            sys.exit(0)

    output_dir.mkdir(parents=True, exist_ok=True)
    deleted = 0
    for item in output_dir.iterdir():
        if item.is_file() or item.is_symlink():
            item.unlink()
            deleted += 1
        elif item.is_dir():
            shutil.rmtree(item)
            deleted += 1

    logger.info("Limpieza completada en '%s' (%d elementos eliminados).", output_dir, deleted)


def resolve_history_log_path(output_dir: Path, custom_log_path: Optional[Path] = None) -> Path:
    """Usa logs/fleet_history.jsonl en producción y un log aislado en carpetas de test."""
    if custom_log_path is not None:
        return custom_log_path
    if output_dir.resolve() == ROUTES_OUTPUT_DIR.resolve():
        return ROOT_DIR / "logs" / "fleet_history.jsonl"
    return output_dir / "fleet_history.jsonl"


def resolve_target_timestamp(
    predictions_path: Path,
    explicit_timestamp: Optional[str] = None,
) -> str:
    """Devuelve el timestamp explícito o la captura más reciente disponible en predicciones."""
    if explicit_timestamp:
        return explicit_timestamp
    if not predictions_path.exists():
        raise FileNotFoundError(
            f"No existe {predictions_path}. Ejecuta sin --skip-predict para generarlo."
        )
    ts_series = pd.read_parquet(predictions_path, columns=["timestamp"])["timestamp"]
    latest_ts = pd.to_datetime(ts_series).max()
    return latest_ts.isoformat()


def append_fleet_history_log(
    log_path: Path,
    plan: RoutePlan,
    output_dir: Path,
    trigger_type: str = "FLEET_BLOCK",
    incident_reason: Optional[str] = None,
) -> Path:
    """Registra el despacho y la posición/carga final de cada furgoneta en formato JSONL."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    final_state_map = {v.vehicle_id: v for v in plan.final_fleet_state}

    vehicles_trace: list[dict[str, Any]] = []
    for route in plan.routes:
        final_v = final_state_map.get(route.vehicle_id)
        vehicles_trace.append(
            {
                "vehicle_id": route.vehicle_id,
                "start_location_type": route.start_location_type,
                "start_station_id": route.start_station_id,
                "end_location_type": route.end_location_type,
                "end_station_id": route.end_station_id,
                "end_latitude": final_v.latitude if final_v else None,
                "end_longitude": final_v.longitude if final_v else None,
                "initial_load": route.initial_load,
                "final_load": route.final_load,
                "stops_count": len(route.stops),
                "total_bikes_moved": route.total_bikes_moved,
                "approach_time_min": route.approach_time_min,
                "route_duration_min": route.route_duration_min,
                "total_shift_block_min": route.total_shift_block_min,
            }
        )

    record = {
        "dispatched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "plan_id": plan.plan_id,
        "timestamp_objetivo": plan.timestamp_objetivo,
        "trigger_type": trigger_type,
        "incident_reason": incident_reason,
        "start_mode": plan.start_mode,
        "return_to_base": plan.return_to_base,
        "tau_mode": plan.tau_mode,
        "regimen": plan.regimen,
        "horizonte_prioritario": plan.horizonte_prioritario,
        "output_dir": str(output_dir),
        "kpis": plan.kpis.model_dump(),
        "vehicles": vehicles_trace,
    }

    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    logger.info("Trazabilidad de flota registrada en %s", log_path)
    return log_path


def run_dispatch_cycle(
    output_dir: Path = ROUTES_OUTPUT_DIR,
    clean_output: bool = False,
    auto_confirm: bool = False,
    reset_depot: bool = False,
    return_to_base: bool = False,
    history_log: Optional[Path] = None,
    skip_etl: bool = False,
    skip_sync: bool = False,
    refresh_apis: bool = False,
    remote_branch: str = "origin/main",
    skip_predict: bool = False,
    last_hours: int = 72,
    model_dir: Path = ROOT_DIR / "models" / "lgbm_v1",
    timestamp_iso: Optional[str] = None,
    tau_mode_override: Optional[float] = None,
    horizonte_override: str = "+1h/+2h",
    contexto_extra: str = "Sin incidencias especiales reportadas en Zaragoza.",
    max_route_min: int = MAX_ROUTE_DURATION_MIN,
    time_limit_sec: int = SOLVER_TIME_LIMIT_SEC,
    generate_map: bool = True,
    use_shift_schedule: bool = True,
    enable_cascade: bool = True,
    trigger_type: str = "FLEET_BLOCK",
    incident_reason: Optional[str] = None,
) -> RoutePlan:
    """Ejecuta un ciclo operativo completo de despacho de flota en bloque."""
    t_global = time.time()

    print("\n" + "=" * 78)
    print("SMARTREBALANCE ZGZ — DESPACHO OPERATIVO EN BLOQUE (v1)")
    print("=" * 78)

    # 1. Limpieza opcional del directorio de salida
    if clean_output:
        clean_output_directory(output_dir, auto_confirm=auto_confirm)

    # 2. ETL rápido (reutilizando caché de APIs y matriz viaria)
    if not skip_etl:
        logger.info(
            "Paso 1/4: Ejecutando ETL rápido (sync_github=%s, refresh_apis=%s)...",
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
        logger.info("Paso 1/4: ETL omitido (--skip-etl). Usando capa Gold actual.")

    # 3. Inferencia batch LightGBM
    predictions_path = DEFAULT_PREDICTIONS_PATH
    if not skip_predict:
        logger.info("Paso 2/4: Ejecutando inferencia LightGBM (últimas %dh)...", last_hours)
        hours_window = None if last_hours <= 0 else last_hours
        run_batch_inference(
            gold_dir=GOLD_DIR,
            model_dir=model_dir,
            output_path=predictions_path,
            latest_only=False,
            last_hours=hours_window,
        )
    else:
        logger.info("Paso 2/4: Inferencia omitida (--skip-predict). Usando %s.", predictions_path)

    # 4. Resolución automática de estado de flota y timestamp objetivo
    resolved_ts = resolve_target_timestamp(predictions_path, timestamp_iso)
    fleet_state_path = output_dir / "fleet_state.json"

    if reset_depot or clean_output or not fleet_state_path.exists():
        start_mode = "depot"
        fleet_state_in = None
        logger.info(
            "Paso 3/4: Origen de flota -> DEPOT (Cogullada). Motivo: %s",
            "reset/clean" if (reset_depot or clean_output) else "primera ejecución sin fleet_state.json",
        )
    else:
        start_mode = "fleet_state"
        fleet_state_in = fleet_state_path
        logger.info("Paso 3/4: Origen de flota -> FLEET_STATE (%s).", fleet_state_in)

    # 5. Agente LLM + Política en cascada + Optimización CVRPPD con OR-Tools
    logger.info("Paso 4/4: Calculando rutas óptimas para timestamp %s...", resolved_ts)
    metadata_path = model_dir / "metadata.json"
    if not metadata_path.exists():
        metadata_path = DEFAULT_METADATA_PATH

    plan = run_single_cycle(
        timestamp_iso=resolved_ts,
        predictions_path=predictions_path,
        dim_stations_path=DEFAULT_DIM_STATIONS_PATH,
        distances_path=DEFAULT_DISTANCES_PATH,
        graph_path=DEFAULT_GRAPH_PATH,
        metadata_path=metadata_path,
        output_dir=output_dir,
        start_mode=start_mode,
        fleet_state_in=fleet_state_in,
        return_to_base=return_to_base,
        tau_mode_override=tau_mode_override,
        horizonte_override=horizonte_override,
        contexto_extra=contexto_extra,
        max_route_min=max_route_min,
        time_limit_sec=time_limit_sec,
        generate_map=generate_map,
        use_shift_schedule=use_shift_schedule,
        enable_cascade=enable_cascade,
    )

    # 6. Registro histórico acumulativo de ubicaciones y cargas de flota
    history_log_path = resolve_history_log_path(output_dir, history_log)
    append_fleet_history_log(
        log_path=history_log_path,
        plan=plan,
        output_dir=output_dir,
        trigger_type=trigger_type,
        incident_reason=incident_reason,
    )

    elapsed = time.time() - t_global
    print(f"[OK] Ciclo operativo completado en {elapsed:.1f}s.")
    print(f"     Estado vivo de flota : {fleet_state_path}")
    print(f"     Historial acumulado  : {history_log_path}\n")
    return plan


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Orquestador operativo end-to-end de SmartRebalance ZGZ "
            "(ETL rápido -> Inferencia LightGBM -> Agente LLM -> Rutas OR-Tools)."
        )
    )

    # --- Control de directorios, estado de flota y turnos ---
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROUTES_OUTPUT_DIR,
        help="Directorio de salida para rutas y fleet_state.json (ej. data/routes_test).",
    )
    parser.add_argument(
        "--clean-output",
        action="store_true",
        help="Vacía el contenido previo de --output-dir antes de empezar (fuerza salida desde Cogullada).",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Omite la confirmación interactiva al usar --clean-output sobre data/routes/.",
    )
    parser.add_argument(
        "--reset-depot",
        action="store_true",
        help="Fuerza salida desde el garaje de Cogullada (cambio de turno) sin borrar rutas anteriores.",
    )
    parser.add_argument(
        "--return-to-base",
        action="store_true",
        help="Incluye trayecto de regreso al garaje de Cogullada tras la última parada.",
    )
    parser.add_argument(
        "--full-fleet",
        action="store_true",
        help="Desactiva el calendario de turnos continuos de 8h y fuerza las 6 furgonetas activas.",
    )
    parser.add_argument(
        "--no-cascade",
        action="store_true",
        help="Desactiva donantes suaves (Nivel 2) y Modo Valle (Nivel 3), usando solo Tier 1 estricto.",
    )
    parser.add_argument(
        "--history-log",
        type=Path,
        default=None,
        help=(
            "Ruta del log acumulativo JSONL. Por defecto: logs/fleet_history.jsonl "
            "si --output-dir es data/routes/, o <output-dir>/fleet_history.jsonl en carpetas de test."
        ),
    )

    # --- Control del pipeline ETL e inferencia ---
    parser.add_argument(
        "--skip-etl",
        action="store_true",
        help="Omite la actualización de ETL/Gold y usa los ficheros actuales de data/gold/.",
    )
    parser.add_argument(
        "--skip-sync",
        action="store_true",
        help="No sincroniza data/raw/historical/ desde GitHub (usa solo archivos locales).",
    )
    parser.add_argument(
        "--refresh-apis",
        action="store_true",
        help="Fuerza la descarga de las APIs estáticas (stations, patterns, etc.). Por defecto usa caché.",
    )
    parser.add_argument(
        "--remote-branch",
        type=str,
        default="origin/main",
        help="Rama remota de GitHub desde la que sincronizar data/raw/historical/.",
    )
    parser.add_argument(
        "--skip-predict",
        action="store_true",
        help="Omite la inferencia LightGBM y reutiliza predictions_lgbm.parquet existente.",
    )
    parser.add_argument(
        "--last-hours",
        type=int,
        default=72,
        help="Ventana de horas recientes a exportar en inferencia (72h recomendadas para criticidad causal).",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=ROOT_DIR / "models" / "lgbm_v1",
        help="Directorio del modelo LightGBM y metadata.json.",
    )

    # --- Control del agente LLM y optimizador OR-Tools ---
    parser.add_argument(
        "--timestamp",
        type=str,
        default=None,
        help="Timestamp ISO objetivo opcional. Si no se indica, usa la captura más reciente de predicciones.",
    )
    parser.add_argument(
        "--tau-mode",
        type=float,
        default=None,
        help="Override manual de tau_mode en [0.0, 1.0] (omite la llamada al agente LLM).",
    )
    parser.add_argument(
        "--horizonte",
        type=str,
        default="+1h/+2h",
        choices=["+1h", "+1h/+2h", "+2h", "+2h/+3h"],
        help="Horizonte prioritario (solo aplicable si se pasa --tau-mode manual).",
    )
    parser.add_argument(
        "--contexto",
        type=str,
        default="Sin incidencias especiales reportadas en Zaragoza.",
        help="Contexto operativo adicional para el agente LLM.",
    )
    parser.add_argument(
        "--max-route-min",
        type=int,
        default=MAX_ROUTE_DURATION_MIN,
        help="Techo máximo en minutos para la ruta operativa entre paradas (por defecto: 90).",
    )
    parser.add_argument(
        "--time-limit-sec",
        type=int,
        default=SOLVER_TIME_LIMIT_SEC,
        help="Tiempo máximo de cómputo de OR-Tools en segundos (por defecto: 15).",
    )
    parser.add_argument(
        "--no-map",
        action="store_true",
        help="No generar el mapa interactivo HTML de Folium.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_dispatch_cycle(
        output_dir=args.output_dir,
        clean_output=args.clean_output,
        auto_confirm=args.yes,
        reset_depot=args.reset_depot,
        return_to_base=args.return_to_base,
        history_log=args.history_log,
        skip_etl=args.skip_etl,
        skip_sync=args.skip_sync,
        refresh_apis=args.refresh_apis,
        remote_branch=args.remote_branch,
        skip_predict=args.skip_predict,
        last_hours=args.last_hours,
        model_dir=args.model_dir,
        timestamp_iso=args.timestamp,
        tau_mode_override=args.tau_mode,
        horizonte_override=args.horizonte,
        contexto_extra=args.contexto,
        max_route_min=args.max_route_min,
        time_limit_sec=args.time_limit_sec,
        generate_map=not args.no_map,
        use_shift_schedule=not args.full_fleet,
        enable_cascade=not args.no_cascade,
    )


if __name__ == "__main__":
    main()