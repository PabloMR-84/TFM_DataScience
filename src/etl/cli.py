"""
src/etl/cli.py
--------------
Orquestador y CLI del pipeline ETL / Arquitectura Medallón (SmartRebalance ZGZ).
Expone `run_etl_pipeline(...)` para ejecución programática desde otros scripts y
`main()` como punto de entrada CLI (`smartrebalance-etl`).
"""

from __future__ import annotations

import argparse
from typing import Optional

from etl.cleaning import (
    clean_historical_snapshots,
    clean_history,
    clean_patterns,
    clean_rankings,
    clean_rebalancing,
    clean_road_network_nodes,
    clean_stations,
)
from etl.io import (
    ROUTING_CACHE_FILES,
    confirm_and_reset_output_dirs,
    fetch_all_raw_data,
    get_road_network_raw,
    load_historical_parquets,
    resolve_routing_matrix_mode,
    save_gold_df,
    save_silver_df,
    sync_historical_from_github,
)
from etl.models_gold import (
    build_dim_calendar,
    build_dim_patterns,
    build_dim_station_distances,
    build_dim_stations,
    build_fact_snapshots,
    build_gold_dataset,
)
from etl.utils import (
    auditar_merge,
    evaluar_cobertura_scheduler,
)


def run_etl_pipeline(
    auto_confirm: bool = False,
    force_download: Optional[bool] = None,
    sync_github: Optional[bool] = None,
    remote_branch: str = "origin/main",
    rebuild_routing_matrix: Optional[bool] = None,
    force_download_graph: bool = False,
) -> None:
    """Ejecuta el pipeline modular completo (Bronze -> Silver -> Gold)."""
    print("=" * 70)
    print("INICIANDO PIPELINE MODULAR SMARTREBALANCE ZGZ (BRONZE - SILVER - GOLD)")
    print("=" * 70)

    # ==========================================================================
    # 0. CONFIRMACIÓN Y LIMPIEZA DE ARCHIVOS PREVIOS (SILVER Y GOLD)
    # ==========================================================================
    confirm_and_reset_output_dirs(
        auto_confirm=auto_confirm,
        preserve_files=ROUTING_CACHE_FILES,
    )

    # ==========================================================================
    # 1. INGESTA CAPA BRONZE (API + HISTÓRICO PARQUET GITHUB)
    # ==========================================================================
    print("\n--- 1. Ingesta Capa Bronze ---")
    raw_data = fetch_all_raw_data(force_download=force_download)
    sync_historical_from_github(sync_github=sync_github, remote_branch=remote_branch)
    df_historical_raw = load_historical_parquets()
    print(f" [OK] Histórico Parquet cargado ({len(df_historical_raw):,} registros).")

    # ==========================================================================
    # 2. TRANSFORMACIÓN Y VALIDACIONES CAPA SILVER
    # ==========================================================================
    print("\n--- 2. Procesamiento y Limpieza Capa Silver ---")
    df_stations_silver = clean_stations(raw_data["stations"])
    df_rebalancing_silver = clean_rebalancing(raw_data["rebalancing"])
    df_rankings_silver = clean_rankings(raw_data["rankings"])
    df_patterns_silver = clean_patterns(raw_data["patterns"])
    df_history_silver = clean_history(raw_data["history"])
    df_historical_silver = clean_historical_snapshots(df_historical_raw)

    save_silver_df(df_stations_silver, "stations_silver.csv")
    save_silver_df(df_rebalancing_silver, "rebalancing_silver.csv")
    save_silver_df(df_rankings_silver, "rankings_silver.csv")
    save_silver_df(df_patterns_silver, "patterns_silver.csv")
    save_silver_df(df_history_silver, "bizi_history_silver.csv")
    save_silver_df(df_historical_silver, "historical_snapshots_silver.parquet")
    print(" [OK] Tablas de la Capa Silver procesadas, validadas y guardadas.")

    # ==========================================================================
    # 3. MODELADO DIMENSIONAL Y EXTRAPOLACIÓN CAPA GOLD
    # ==========================================================================
    print("\n--- 3. Construcción Modelo Estrella y Extrapolación Capa Gold ---")
    df_dim_stations = build_dim_stations(df_stations_silver)
    df_dim_patterns = build_dim_patterns(df_patterns_silver)
    df_fact_snapshots = build_fact_snapshots(df_historical_silver)
    df_dim_calendar = build_dim_calendar(df_fact_snapshots, df_history_silver)

    df_gold = build_gold_dataset(
        df_snapshots_gold=df_fact_snapshots,
        df_calendar=df_dim_calendar,
        df_stations_gold=df_dim_stations,
        df_patterns_gold=df_dim_patterns,
        df_rankings_silver=df_rankings_silver,
        df_history_silver=df_history_silver,
    )

    auditar_merge(
        df_izq=df_fact_snapshots,
        df_der=df_dim_calendar,
        df_resultado=df_gold,
        nombre_union="Dataset Gold Final Integration",
        strict=True,
    )

    # ==========================================================================
    # 4. RED VIARIA DE ZARAGOZA Y MATRIZ DE DISTANCIAS OD (OPCIONAL / CACHEADA)
    # ==========================================================================
    print("\n--- 4. Red Viaria de Zaragoza y Matriz de Distancias OD ---")
    should_rebuild_routing = resolve_routing_matrix_mode(
        rebuild_routing_matrix=rebuild_routing_matrix
    )
    if should_rebuild_routing:
        road_graph = get_road_network_raw(replace_file=force_download_graph)
        df_road_nodes_silver = clean_road_network_nodes(df_stations_silver, road_graph)
        save_silver_df(df_road_nodes_silver, "road_network_nodes_silver.parquet")
        print(
            f" [OK] Nodos viarios mapeados en Silver ({len(df_road_nodes_silver)} estaciones)."
        )

        df_dim_station_distances = build_dim_station_distances(
            df_road_nodes_silver=df_road_nodes_silver,
            road_graph=road_graph,
        )
        save_gold_df(df_dim_station_distances, "dim_station_distances.parquet")

    # ==========================================================================
    # 5. AUDITORÍA DE COBERTURA OPERATIVA DEL SCHEDULER
    # ==========================================================================
    print("\n--- 5. Auditoría de Cobertura del Scheduler ---")
    if not df_fact_snapshots.empty:
        df_cobertura = evaluar_cobertura_scheduler(
            df_snapshots=df_fact_snapshots,
            df_stations=df_dim_stations,
            df_calendar=df_dim_calendar,
            frecuencia_minutos=10,
            timestamp_col="timestamp",
            station_id_col="station_id",
        )
        save_gold_df(df_cobertura, "coverage_report.parquet")
        save_gold_df(df_cobertura, "coverage_report.csv")

    # ==========================================================================
    # 6. PERSISTENCIA FINAL EN CAPA GOLD
    # ==========================================================================
    save_gold_df(df_dim_stations, "dim_stations.parquet")
    save_gold_df(df_dim_patterns, "dim_patterns.parquet")
    save_gold_df(df_dim_calendar, "dim_calendar.parquet")
    save_gold_df(df_fact_snapshots, "fact_station_snapshots.parquet")
    save_gold_df(df_gold, "df_gold.parquet")
    print(" [OK] Tablas dimensionales y dataset Gold guardados exitosamente en data/gold/.")

    print("=" * 70)
    print("PIPELINE ETL COMPLETADO EXITOSAMENTE")
    print("=" * 70)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ejecuta el pipeline ETL (Bronze -> Silver -> Gold) de SmartRebalance ZGZ."
    )
    parser.add_argument(
        "--auto-confirm",
        action="store_true",
        help="Omite la confirmación interactiva al limpiar Silver y Gold.",
    )
    parser.add_argument(
        "--force-download",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Fuerza descarga de la API (--force-download) o usa caché local (--no-force-download).",
    )
    parser.add_argument(
        "--sync-github",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Sincroniza el histórico Parquet desde GitHub (--sync-github / --no-sync-github).",
    )
    parser.add_argument(
        "--remote-branch",
        type=str,
        default="origin/main",
        help="Rama remota de GitHub para sincronizar el histórico (por defecto: origin/main).",
    )
    parser.add_argument(
        "--rebuild-routing-matrix",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Recalcula la matriz viaria OD (--rebuild-routing-matrix) o conserva caché (--no-rebuild-routing-matrix).",
    )
    parser.add_argument(
        "--force-download-graph",
        action="store_true",
        help="Fuerza la redescarga del grafo OSMnx de Zaragoza.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_etl_pipeline(
        auto_confirm=args.auto_confirm,
        force_download=args.force_download,
        sync_github=args.sync_github,
        remote_branch=args.remote_branch,
        rebuild_routing_matrix=args.rebuild_routing_matrix,
        force_download_graph=args.force_download_graph,
    )


if __name__ == "__main__":
    main()