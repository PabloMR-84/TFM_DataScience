"""
scripts/main_BBDD.py
--------------------
Orquestador principal del pipeline ETL / Arquitectura Medallón (SmartRebalance ZGZ).
Ejecuta la confirmación de regeneración limpia de Silver y Gold (preservando la
caché estática de la matriz viaria salvo recálculo explícito), la ingesta en Bronze
(con control independiente para caché local de la API [U/r], actualización del
histórico desde GitHub [s/N] y grafo viario OSMnx), las transformaciones y
validaciones de rango en Silver, el modelado dimensional unificado en Gold (con
diagnóstico explícito de Cold Start, matriz de distancias viarias OD y prevención
estricta de fuga temporal en rankings, patrones y contexto diario) y los controles
de cardinalidad y cobertura operativa de capturas.
"""

from typing import Optional

from etl.io import (
    ROUTING_CACHE_FILES,
    confirm_and_reset_output_dirs,
    fetch_all_raw_data,
    get_road_network_raw,
    resolve_routing_matrix_mode,
    sync_historical_from_github,
    load_historical_parquets,
    save_silver_df,
    save_gold_df,
)
from etl.cleaning import (
    clean_stations,
    clean_rebalancing,
    clean_rankings,
    clean_patterns,
    clean_history,
    clean_historical_snapshots,
    clean_road_network_nodes,
)
from etl.models_gold import (
    build_dim_stations,
    build_dim_patterns,
    build_dim_calendar,
    build_dim_station_distances,
    build_fact_snapshots,
    build_gold_dataset,
)
from etl.utils import (
    auditar_merge,
    evaluar_cobertura_scheduler,
)


def main(
    auto_confirm: bool = False,
    force_download: Optional[bool] = None,
    sync_github: Optional[bool] = None,
    remote_branch: str = "origin/main",
    rebuild_routing_matrix: Optional[bool] = None,
    force_download_graph: bool = False,
) -> None:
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


if __name__ == "__main__":
    main()