"""Capa puente entre el frontal Streamlit (app/) y los paquetes internos (src/)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from orchestration.dispatch import resolve_history_log_path, run_dispatch_cycle
from routing.config import (
    DEFAULT_PREDICTIONS_PATH,
    NUM_VEHICLES,
    ROOT_DIR,
    ROUTES_OUTPUT_DIR,
    TIMEZONE,
)
from routing.export import load_fleet_state_json
from routing.schemas import RoutePlan, VehicleState
from routing.shifts import resolve_shift_fleet_plan, split_fleet_by_shift

ROUTES_TEST_DIR: Path = ROOT_DIR / "data" / "routes_test"
AGENT_LOG_PATH: Path = ROOT_DIR / "logs" / "agent_decisions.jsonl"
MODEL_METADATA_PATH: Path = ROOT_DIR / "models" / "lgbm_v1" / "metadata.json"

STANDBY_LABEL: str = (
    "En reserva / Mantenimiento preventivo (retirada de averiadas / recarga en base)"
)


def configure_runtime_secrets() -> dict[str, bool]:
    """Inyecta secretos desde st.secrets en os.environ con respaldo en .env."""
    load_dotenv(ROOT_DIR / ".env")
    for key in ("GEMINI_API_KEY", "BIZI_API_KEY"):
        if not os.environ.get(key):
            try:
                if key in st.secrets:
                    os.environ[key] = str(st.secrets[key])
            except Exception:
                pass
    return {
        "gemini": bool(os.environ.get("GEMINI_API_KEY")),
        "bizi": bool(os.environ.get("BIZI_API_KEY")),
    }


def get_output_dir(env_mode: str) -> Path:
    """Devuelve el directorio de salida según el entorno elegido en la barra lateral."""
    if env_mode == "Producción (data/routes)":
        return ROUTES_OUTPUT_DIR
    return ROUTES_TEST_DIR


def load_available_timestamps(
    predictions_path: Path = DEFAULT_PREDICTIONS_PATH,
    max_items: int = 120,
) -> list[str]:
    """Lee los timestamps recientes disponibles en predictions_lgbm.parquet."""
    if not predictions_path.exists():
        return []
    try:
        df_ts = pd.read_parquet(predictions_path, columns=["timestamp"])
        ts = pd.to_datetime(df_ts["timestamp"], utc=False)
        if ts.dt.tz is None:
            ts = ts.dt.tz_localize(TIMEZONE)
        else:
            ts = ts.dt.tz_convert(TIMEZONE)
        unicos = ts.drop_duplicates().sort_values(ascending=False).head(max_items)
        return [t.isoformat() for t in unicos]
    except Exception:
        return []


def load_current_fleet_state(output_dir: Path) -> Optional[list[VehicleState]]:
    """Carga fleet_state.json si existe en el directorio de salida."""
    state_path = output_dir / "fleet_state.json"
    if not state_path.exists():
        return None
    try:
        return load_fleet_state_json(state_path)
    except Exception:
        return None


def load_latest_plan_artifacts(
    output_dir: Path,
) -> tuple[Optional[RoutePlan], Optional[str], Optional[Path], Optional[Path]]:
    """Carga el último route_*.json y su mapa .html asociado en output_dir."""
    if not output_dir.exists():
        return None, None, None, None

    json_files = sorted(
        output_dir.glob("route_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not json_files:
        return None, None, None, None

    plan_path = json_files[0]
    try:
        plan = RoutePlan.model_validate_json(plan_path.read_text(encoding="utf-8"))
    except Exception:
        return None, None, None, None

    html_path = plan_path.with_suffix(".html")
    map_html: Optional[str] = None
    if html_path.exists():
        map_html = html_path.read_text(encoding="utf-8")
    else:
        html_path = None

    return plan, map_html, plan_path, html_path


def load_jsonl_records(path: Path) -> list[dict[str, Any]]:
    """Lee un fichero JSONL devolviendo una lista de diccionarios."""
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def load_fleet_history(output_dir: Path) -> list[dict[str, Any]]:
    """Carga el histórico acumulativo de ciclos (logs/ o aislado en routes_test/)."""
    history_path = resolve_history_log_path(output_dir)
    return load_jsonl_records(history_path)


def load_agent_decisions(log_path: Path = AGENT_LOG_PATH) -> list[dict[str, Any]]:
    """Carga el registro LLMOps de decisiones del agente autónomo."""
    return load_jsonl_records(log_path)


def find_matching_agent_decision(
    plan: RoutePlan,
    decisions: Optional[list[dict[str, Any]]] = None,
) -> Optional[dict[str, Any]]:
    """Busca en agent_decisions.jsonl la decisión más reciente asociada a un RoutePlan."""
    records = decisions if decisions is not None else load_agent_decisions()
    if not records:
        return None

    target_ts = pd.Timestamp(plan.timestamp_objetivo)
    for rec in reversed(records):
        try:
            rec_ts = pd.Timestamp(rec.get("timestamp_objetivo", ""))
            rec_tau = float(rec.get("decision", {}).get("tau_mode", -1.0))
            if abs((rec_ts - target_ts).total_seconds()) <= 600 and abs(rec_tau - plan.tau_mode) < 1e-3:
                return rec
        except Exception:
            continue
    return None


def load_model_metadata(metadata_path: Path = MODEL_METADATA_PATH) -> Optional[dict[str, Any]]:
    """Carga models/lgbm_v1/metadata.json para auditoría de versión y umbrales."""
    if not metadata_path.exists():
        return None
    try:
        return json.loads(metadata_path.read_text(encoding="utf-8"))
    except Exception:
        return None


def get_shift_overview(plan: RoutePlan) -> dict[str, Any]:
    """Calcula el resumen del turno continuo de 8 h y separa flota activa vs. en reserva."""
    ts = pd.Timestamp(plan.timestamp_objetivo)
    shift_plan = resolve_shift_fleet_plan(ts=ts, max_fleet=NUM_VEHICLES)

    active_ids = {r.vehicle_id for r in plan.routes}
    active_fleet, standby_fleet = split_fleet_by_shift(
        fleet_state=plan.final_fleet_state,
        active_vans=len(active_ids) if active_ids else shift_plan["active_vans"],
    )
    # Asegurar coherencia exacta entre los vehículos planificados y los standby
    standby_ids = [
        v.vehicle_id for v in standby_fleet if v.vehicle_id not in active_ids
    ]
    if not standby_ids and len(active_ids) < NUM_VEHICLES:
        all_ids = [f"VAN_{i:02d}" for i in range(1, NUM_VEHICLES + 1)]
        standby_ids = [vid for vid in all_ids if vid not in active_ids]

    return {
        "day_type": shift_plan["day_type"],
        "hour": shift_plan["hour"],
        "active_vans_scheduled": shift_plan["active_vans"],
        "standby_vans_scheduled": shift_plan["standby_vans"],
        "active_shifts": shift_plan["active_shifts"],
        "active_vehicle_ids": sorted(active_ids),
        "standby_vehicle_ids": standby_ids,
        "standby_label": STANDBY_LABEL,
        "active_fleet_count": len(active_fleet),
    }


def execute_dispatch_from_ui(
    output_dir: Path,
    clean_output: bool,
    reset_depot: bool,
    return_to_base: bool,
    skip_etl: bool,
    skip_predict: bool,
    timestamp_iso: Optional[str],
    tau_mode_override: Optional[float],
    horizonte_override: str,
    contexto_extra: str,
    use_shift_schedule: bool = True,
    enable_cascade: bool = True,
) -> tuple[RoutePlan, Optional[str], Optional[Path], Optional[Path]]:
    """Lanza run_dispatch_cycle con auto_confirm=True y devuelve el plan y su mapa HTML."""
    configure_runtime_secrets()

    plan = run_dispatch_cycle(
        output_dir=output_dir,
        clean_output=clean_output,
        auto_confirm=True,  # Obligatorio en Streamlit para no bloquear con input()
        reset_depot=reset_depot,
        return_to_base=return_to_base,
        skip_etl=skip_etl,
        skip_predict=skip_predict,
        timestamp_iso=timestamp_iso,
        tau_mode_override=tau_mode_override,
        horizonte_override=horizonte_override,
        contexto_extra=contexto_extra,
        generate_map=True,
        use_shift_schedule=use_shift_schedule,
        enable_cascade=enable_cascade,
    )

    plan_path = output_dir / f"{plan.plan_id}.json"
    html_path = output_dir / f"{plan.plan_id}.html"
    map_html = html_path.read_text(encoding="utf-8") if html_path.exists() else None
    return plan, map_html, plan_path if plan_path.exists() else None, html_path if html_path.exists() else None