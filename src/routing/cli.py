"""CLI para ejecutar un ciclo de optimización de rutas en SmartRebalance ZGZ."""

from __future__ import annotations

import argparse
import logging
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional
from zoneinfo import ZoneInfo

import pandas as pd

from routing.config import (
    DEFAULT_DIM_STATIONS_PATH,
    DEFAULT_DISTANCES_PATH,
    DEFAULT_GRAPH_PATH,
    DEFAULT_PREDICTIONS_PATH,
    MAX_ROUTE_DURATION_MIN,
    ROOT_DIR,
    ROUTES_OUTPUT_DIR,
    SOLVER_TIME_LIMIT_SEC,
    TIMEZONE,
)
from routing.demand import DEFAULT_METADATA_PATH, build_station_demands
from routing.export import (
    export_routes_map_html,
    load_fleet_state_json,
    save_fleet_state_json,
    save_route_plan_json,
)
from routing.network import load_road_network
from routing.solver import (
    build_default_depot_fleet_state,
    build_virtual_fleet_state,
    solve_cvrppd,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def _infer_regimen(tau: float) -> Literal["REACTIVO", "HIBRIDO", "PREDICTIVO"]:
    if tau <= 0.35:
        return "REACTIVO"
    if tau <= 0.70:
        return "HIBRIDO"
    return "PREDICTIVO"


def parse_args() -> argparse.Namespace:
    now_iso = datetime.now(ZoneInfo(TIMEZONE)).isoformat(timespec="seconds")
    parser = argparse.ArgumentParser(
        description="Ejecuta un ciclo de optimización de rutas CVRPPD para las 6 furgonetas de Bizi Zaragoza."
    )
    parser.add_argument(
        "--timestamp",
        type=str,
        default=now_iso,
        help="Timestamp ISO objetivo (por defecto: hora actual en Europe/Madrid).",
    )
    parser.add_argument(
        "--start-mode",
        type=str,
        choices=["depot", "fleet_state", "virtual"],
        default="depot",
        help="Origen de las furgonetas: 'depot' (Cogullada), 'fleet_state' (JSON previo) o 'virtual'.",
    )
    parser.add_argument(
        "--fleet-state-in",
        type=Path,
        default=None,
        help="Ruta al fleet_state.json de entrada (requerido si --start-mode fleet_state).",
    )
    parser.add_argument(
        "--return-to-base",
        action="store_true",
        help="Si se activa, añade el trayecto de regreso al garaje de Cogullada tras la última parada.",
    )
    parser.add_argument(
        "--tau-mode",
        type=float,
        default=None,
        help="Override manual de tau_mode en [0.0, 1.0]. Si no se indica, se consulta al agente LLM.",
    )
    parser.add_argument(
        "--horizonte",
        type=str,
        default="+1h/+2h",
        choices=["+1h", "+1h/+2h", "+2h", "+2h/+3h"],
        help="Horizonte prioritario (solo usado si se pasa --tau-mode manual).",
    )
    parser.add_argument(
        "--contexto",
        type=str,
        default="Sin incidencias especiales reportadas en Zaragoza.",
        help="Contexto operativo adicional para el agente LLM.",
    )
    parser.add_argument(
        "--predictions-path",
        type=Path,
        default=DEFAULT_PREDICTIONS_PATH,
        help="Ruta al parquet de predicciones de LightGBM.",
    )
    parser.add_argument(
        "--dim-stations-path",
        type=Path,
        default=DEFAULT_DIM_STATIONS_PATH,
        help="Ruta a dim_stations.parquet.",
    )
    parser.add_argument(
        "--distances-path",
        type=Path,
        default=DEFAULT_DISTANCES_PATH,
        help="Ruta a dim_station_distances.parquet.",
    )
    parser.add_argument(
        "--graph-path",
        type=Path,
        default=DEFAULT_GRAPH_PATH,
        help="Ruta a zaragoza_drive.graphml (para conectar Cogullada y trazar mapa calle a calle).",
    )
    parser.add_argument(
        "--metadata-path",
        type=Path,
        default=DEFAULT_METADATA_PATH,
        help="Ruta a models/lgbm_v1/metadata.json para cargar umbrales calibrados.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROUTES_OUTPUT_DIR,
        help="Directorio de salida para route_plan.json, fleet_state.json y mapa HTML.",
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
        help="Límite de cómputo de OR-Tools en segundos (por defecto: 15).",
    )
    parser.add_argument(
        "--no-map",
        action="store_true",
        help="No generar el mapa interactivo HTML de Folium.",
    )
    return parser.parse_args()


def run_single_cycle(
    timestamp_iso: str,
    predictions_path: Path = DEFAULT_PREDICTIONS_PATH,
    dim_stations_path: Path = DEFAULT_DIM_STATIONS_PATH,
    distances_path: Path = DEFAULT_DISTANCES_PATH,
    graph_path: Optional[Path] = DEFAULT_GRAPH_PATH,
    metadata_path: Optional[Path] = DEFAULT_METADATA_PATH,
    output_dir: Path = ROUTES_OUTPUT_DIR,
    start_mode: Literal["depot", "fleet_state", "virtual"] = "depot",
    fleet_state_in: Optional[Path] = None,
    return_to_base: bool = False,
    tau_mode_override: Optional[float] = None,
    horizonte_override: str = "+1h/+2h",
    contexto_extra: str = "Sin incidencias especiales reportadas en Zaragoza.",
    max_route_min: int = MAX_ROUTE_DURATION_MIN,
    time_limit_sec: int = SOLVER_TIME_LIMIT_SEC,
    generate_map: bool = True,
):
    """Ejecuta un ciclo completo de planificación de rutas y persiste los artefactos."""
    # 1. Determinar tau_mode (override manual o agente LLM autónomo)
    if tau_mode_override is not None:
        tau_mode = float(tau_mode_override)
        regimen = _infer_regimen(tau_mode)
        horizonte = horizonte_override
        logger.info("Usando tau_mode manual: %.2f (%s, %s)", tau_mode, regimen, horizonte)
    else:
        from agent.graph import decidir_tau

        log_path = ROOT_DIR / "logs" / "agent_decisions.jsonl"
        res_agent = decidir_tau(
            timestamp_iso=timestamp_iso,
            predictions_path=predictions_path,
            contexto_extra=contexto_extra,
            log_path=log_path,
        )
        dec = res_agent["decision"]
        tau_mode = float(dec["tau_mode"])
        regimen = dec["regimen"]
        horizonte = dec["horizonte_prioritario"]
        logger.info(
            "Decisión del agente (%s): tau=%.2f | %s | %s",
            res_agent["fuente_decision"],
            tau_mode,
            regimen,
            horizonte,
        )

    # 2. Estado inicial de la flota
    if start_mode == "depot":
        fleet_state = build_default_depot_fleet_state()
    elif start_mode == "virtual":
        fleet_state = build_virtual_fleet_state()
    else:
        if fleet_state_in is None:
            raise ValueError("Debes indicar --fleet-state-in cuando --start-mode es 'fleet_state'.")
        fleet_state = load_fleet_state_json(fleet_state_in)

    # 3. Carga de datos, red viaria y demanda neta
    df_predictions = pd.read_parquet(predictions_path)
    df_stations = pd.read_parquet(dim_stations_path)
    network = load_road_network(
        distances_path=distances_path,
        dim_stations_path=dim_stations_path,
        graph_path=graph_path,
    )
    ts_real, candidates_df = build_station_demands(
        df_predictions=df_predictions,
        df_stations=df_stations,
        timestamp_iso=timestamp_iso,
        tau_mode=tau_mode,
        horizonte_prioritario=horizonte,
        metadata_path=metadata_path,
    )

    # 4. Resolución CVRPPD con OR-Tools
    plan = solve_cvrppd(
        candidates_df=candidates_df,
        network=network,
        fleet_state=fleet_state,
        timestamp_objetivo=ts_real,
        tau_mode=tau_mode,
        regimen=regimen,
        horizonte_prioritario=horizonte,
        start_mode=start_mode,
        return_to_base=return_to_base,
        max_route_duration_min=max_route_min,
        time_limit_sec=time_limit_sec,
    )

    # 5. Exportación de artefactos
    output_dir.mkdir(parents=True, exist_ok=True)
    plan_path = save_route_plan_json(plan, output_dir / f"{plan.plan_id}.json")
    state_path = save_fleet_state_json(plan.final_fleet_state, output_dir / "fleet_state.json")

    map_path = None
    if generate_map:
        map_path = export_routes_map_html(
            plan=plan,
            output_path=output_dir / f"{plan.plan_id}.html",
            graph_path=graph_path,
            initial_fleet_state=fleet_state,
        )

    # Resumen por consola
    k = plan.kpis
    print("\n" + "=" * 72)
    print(f"PLAN DE RUTAS GENERADO: {plan.plan_id}")
    print(f"Timestamp: {plan.timestamp_objetivo} | tau={plan.tau_mode:.2f} ({plan.regimen}, {plan.horizonte_prioritario})")
    print(f"Origen: {plan.start_mode} ({plan.depot_address}) | Regreso a base: {plan.return_to_base}")
    print("-" * 72)
    print(f"Furgonetas activas : {k.active_vehicles}/6 | Paradas: {k.total_stops} (candidatas: {k.stations_candidates})")
    print(f"Bicis movidas      : {k.total_bikes_moved} (PICKUP: {k.total_pickups} | DROPOFF: {k.total_dropoffs})")
    print(f"Aproximación media : {k.avg_approach_time_min:.1f} min | Ruta máx: {k.max_route_duration_min:.1f} min (límite {max_route_min} min)")
    print(f"Distancia total    : {k.total_distance_km:.2f} km (Aprox: {k.total_approach_distance_km:.2f} km | Ruta: {k.total_route_distance_km:.2f} km)")
    print(f"Artefactos         : {plan_path.name}, {state_path.name}" + (f", {map_path.name}" if map_path else ""))
    print("=" * 72 + "\n")

    return plan


def main() -> None:
    args = parse_args()
    run_single_cycle(
        timestamp_iso=args.timestamp,
        predictions_path=args.predictions_path,
        dim_stations_path=args.dim_stations_path,
        distances_path=args.distances_path,
        graph_path=args.graph_path,
        metadata_path=args.metadata_path,
        output_dir=args.output_dir,
        start_mode=args.start_mode,
        fleet_state_in=args.fleet_state_in,
        return_to_base=args.return_to_base,
        tau_mode_override=args.tau_mode,
        horizonte_override=args.horizonte,
        contexto_extra=args.contexto,
        max_route_min=args.max_route_min,
        time_limit_sec=args.time_limit_sec,
        generate_map=not args.no_map,
    )


if __name__ == "__main__":
    main()