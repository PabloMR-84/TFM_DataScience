"""Capa puente entre el frontal Streamlit (app/) y los paquetes internos (src/)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import hashlib
import hmac
from urllib.parse import quote, unquote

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
DEMO_DIR: Path = ROOT_DIR / "data" / "demo"
AGENT_LOG_PATH: Path = ROOT_DIR / "logs" / "agent_decisions.jsonl"
MODEL_METADATA_PATH: Path = ROOT_DIR / "models" / "lgbm_v1" / "metadata.json"
FLEET_OPERATORS_PATH: Path = ROOT_DIR / "data" / "fleet" / "fleet_operators.json"

STANDBY_LABEL: str = (
    "En reserva / Mantenimiento preventivo (retirada de averiadas / recarga en base)"
)


def configure_runtime_secrets() -> dict[str, bool]:
    """Inyecta secretos desde st.secrets en os.environ con respaldo en .env."""
    load_dotenv(ROOT_DIR / ".env")
    for key in ("GEMINI_API_KEY", "BIZI_API_KEY", "ADMIN_PASSWORD", "ENABLE_DEMO_MODE"):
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


def is_demo_mode_enabled() -> bool:
    """Indica si el acceso al Modo Demo está habilitado en secrets.toml o .env."""
    raw_val: Any = None
    try:
        if "ENABLE_DEMO_MODE" in st.secrets:
            raw_val = st.secrets["ENABLE_DEMO_MODE"]
    except Exception:
        pass

    if raw_val is None:
        raw_val = os.environ.get("ENABLE_DEMO_MODE", "true")

    if isinstance(raw_val, bool):
        return raw_val
    return str(raw_val).strip().lower() in ("1", "true", "yes", "si", "sí", "on")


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
        output_dir.rglob("route_*.json"),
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


def load_training_history(
    history_path: Path = ROOT_DIR / "models" / "lgbm_v1" / "training_history.jsonl",
) -> list[dict[str, Any]]:
    """Carga el historial acumulativo de entrenamientos (training_history.jsonl)."""
    return load_jsonl_records(history_path)


def format_unit_name(vehicle_id: str) -> str:
    """Convierte 'VAN_01' -> 'Unidad 01' (o 'VAN_01 · Nombre' -> 'Unidad 01 · Nombre')."""
    if not vehicle_id:
        return ""
    if " · " in vehicle_id:
        vid, rest = vehicle_id.split(" · ", 1)
        return f"{format_unit_name(vid)} · {rest}"
    if vehicle_id.startswith("VAN_"):
        return f"Unidad {vehicle_id.replace('VAN_', '', 1)}"
    return vehicle_id

def resolve_van_operators(
    day_type: str,
    hour: int,
    operators_path: Path = FLEET_OPERATORS_PATH,
) -> dict[str, str]:
    """Devuelve {vehicle_id: 'VAN_01 · Nombre'} según turno activo, o 'VAN_01' por defecto."""
    default_labels = {f"VAN_{i:02d}": f"VAN_{i:02d}" for i in range(1, NUM_VEHICLES + 1)}
    if not operators_path.exists():
        return default_labels

    try:
        raw = json.loads(operators_path.read_text(encoding="utf-8"))
        day_cfg = raw.get(day_type, {})
        if not isinstance(day_cfg, dict):
            return default_labels

        active_shift_names: list[str] = []
        if day_type == "WEEKDAY":
            if hour >= 22 or hour < 6:
                active_shift_names.append("Noche")
            if 6 <= hour < 14:
                active_shift_names.append("Mañana Base")
            if 7 <= hour < 15:
                active_shift_names.append("Refuerzo Mañana")
            if 14 <= hour < 22:
                active_shift_names.append("Tarde")
        else:
            if 0 <= hour < 8:
                active_shift_names.append("Noche")
            if 8 <= hour < 16:
                active_shift_names.append("Mañana")
            if 13 <= hour < 21:
                active_shift_names.append("Refuerzo Ocio")
            if 16 <= hour < 24:
                active_shift_names.append("Tarde-Noche")

        for shift_name in active_shift_names:
            shift_map = day_cfg.get(shift_name, {})
            if not isinstance(shift_map, dict):
                continue
            for vid in list(default_labels.keys()):
                op_name = str(shift_map.get(vid, "")).strip()
                if op_name:
                    default_labels[vid] = f"{vid} · {op_name}"
    except Exception:
        return default_labels

    return default_labels


def _resolve_effective_day_type(
    ts: pd.Timestamp,
    active_vans_count: Optional[int] = None,
) -> tuple[str, bool]:
    """Devuelve (day_type_effective, is_holiday) respetando festivos de dim_calendar."""
    target_date = ts.date()
    cal_path = ROOT_DIR / "data" / "gold" / "dim_calendar.parquet"

    if cal_path.exists():
        try:
            df_cal = pd.read_parquet(cal_path)
            date_col = next(
                (c for c in ("date_key", "date") if c in df_cal.columns),
                None,
            )
            if date_col is not None:
                cal_dates = pd.to_datetime(df_cal[date_col]).dt.date
                match = df_cal.loc[cal_dates == target_date]
                if not match.empty:
                    row = match.iloc[0]
                    is_hol = bool(row.get("is_holiday", False))
                    d_eff = str(row.get("day_type_effective", "")).upper()
                    if d_eff in ("WEEKDAY", "WEEKEND"):
                        return d_eff, is_hol
                    return ("WEEKEND" if (is_hol or ts.dayofweek >= 5) else "WEEKDAY"), is_hol
        except Exception:
            pass

    # Respaldo 1: inferir desde el calendario base
    day_type = "WEEKEND" if ts.dayofweek >= 5 else "WEEKDAY"
    is_holiday = False

    # Respaldo 2: si es L-V pero el plan coincide con la dotación de festivo/WEEKEND
    if day_type == "WEEKDAY" and active_vans_count is not None:
        wd_vans = resolve_shift_fleet_plan(ts=ts, day_type_effective="WEEKDAY", max_fleet=NUM_VEHICLES)["active_vans"]
        we_vans = resolve_shift_fleet_plan(ts=ts, day_type_effective="WEEKEND", max_fleet=NUM_VEHICLES)["active_vans"]
        if active_vans_count != wd_vans and active_vans_count == we_vans:
            day_type = "WEEKEND"
            is_holiday = True

    return day_type, is_holiday


def get_shift_overview(plan: RoutePlan) -> dict[str, Any]:
    """Calcula el resumen del turno continuo de 8 h y separa flota activa vs. en reserva."""
    ts = pd.Timestamp(plan.timestamp_objetivo)
    active_ids = {r.vehicle_id for r in plan.routes}

    day_type_eff, is_holiday = _resolve_effective_day_type(
        ts=ts,
        active_vans_count=len(active_ids) if active_ids else None,
    )
    shift_plan = resolve_shift_fleet_plan(
        ts=ts,
        day_type_effective=day_type_eff,
        max_fleet=NUM_VEHICLES,
    )

    active_fleet, standby_fleet = split_fleet_by_shift(
        fleet_state=plan.final_fleet_state,
        active_vans=len(active_ids) if active_ids else shift_plan["active_vans"],
    )
    standby_ids = [
        v.vehicle_id for v in standby_fleet if v.vehicle_id not in active_ids
    ]
    if not standby_ids and len(active_ids) < NUM_VEHICLES:
        all_ids = [f"VAN_{i:02d}" for i in range(1, NUM_VEHICLES + 1)]
        standby_ids = [vid for vid in all_ids if vid not in active_ids]

    van_labels = resolve_van_operators(
        day_type=shift_plan["day_type"],
        hour=shift_plan["hour"],
    )

    return {
        "day_type": shift_plan["day_type"],
        "is_holiday": is_holiday,
        "hour": shift_plan["hour"],
        "active_vans_scheduled": shift_plan["active_vans"],
        "standby_vans_scheduled": shift_plan["standby_vans"],
        "active_shifts": shift_plan["active_shifts"],
        "active_vehicle_ids": sorted(active_ids),
        "standby_vehicle_ids": standby_ids,
        "standby_label": STANDBY_LABEL,
        "active_fleet_count": len(active_fleet),
        "van_labels": van_labels,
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

    day_dir = output_dir / pd.Timestamp(plan.timestamp_objetivo).strftime("%Y-%m-%d")
    plan_path = day_dir / f"{plan.plan_id}.json"
    html_path = day_dir / f"{plan.plan_id}.html"

    # Respaldo por si el archivo se guardó en la raíz o en otra subcarpeta
    if not plan_path.exists():
        plan_path = next(output_dir.rglob(f"{plan.plan_id}.json"), plan_path)
    if not html_path.exists():
        html_path = next(output_dir.rglob(f"{plan.plan_id}.html"), html_path)

    map_html = html_path.read_text(encoding="utf-8") if html_path.exists() else None
    return plan, map_html, plan_path if plan_path.exists() else None, html_path if html_path.exists() else None


def verify_admin_password(password: str) -> bool:
    """Valida la clave de administrador contra .env o .streamlit/secrets.toml."""
    expected = os.environ.get("ADMIN_PASSWORD", "")
    if not expected:
        try:
            expected = str(st.secrets.get("ADMIN_PASSWORD", ""))
        except Exception:
            expected = ""
    return bool(expected) and password == expected


def load_all_operator_names(operators_path: Path = FLEET_OPERATORS_PATH) -> list[str]:
    """Devuelve toda la plantilla ordenada alfabéticamente desde fleet_operators.json."""
    if not operators_path.exists():
        return []
    try:
        raw = json.loads(operators_path.read_text(encoding="utf-8"))
        names: set[str] = set()
        if isinstance(raw.get("OPERATOR_PINS"), dict):
            names.update(raw["OPERATOR_PINS"].keys())
        if isinstance(raw.get("WEEKLY_ROSTER_40H"), dict):
            names.update(raw["WEEKLY_ROSTER_40H"].keys())
        for day_key in ("WEEKDAY", "WEEKEND"):
            for shift_map in raw.get(day_key, {}).values():
                if isinstance(shift_map, dict):
                    names.update(str(v).strip() for v in shift_map.values() if str(v).strip())
        return sorted(names)
    except Exception:
        return []


def verify_operator_pin(
    operator_name: str,
    pin: str,
    operators_path: Path = FLEET_OPERATORS_PATH,
) -> bool:
    """Valida la clave individual del operario en OPERATOR_PINS."""
    if not operators_path.exists():
        return False
    try:
        raw = json.loads(operators_path.read_text(encoding="utf-8"))
        pins = raw.get("OPERATOR_PINS", {})
        expected = str(pins.get(operator_name, "")).strip()
        return bool(expected) and pin.strip() == expected
    except Exception:
        return False


def load_weekly_roster_data(
    operators_path: Path = FLEET_OPERATORS_PATH,
) -> dict[str, Any]:
    """Carga el cuadrante semanal (WEEKLY_ROSTER_40H, WEEKDAY y WEEKEND) desde fleet_operators.json."""
    if not operators_path.exists():
        return {}
    try:
        return json.loads(operators_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def clear_routes_cache(output_dir: Path) -> int:
    """Elimina rutas previas (route_*.json, route_*.html) y fleet_state.json para resetear a base."""
    if not output_dir.exists():
        return 0

    removed = 0
    for pattern in ("route_*.json", "route_*.html", "fleet_state.json"):
        for file_path in output_dir.rglob(pattern):
            try:
                file_path.unlink()
                removed += 1
            except OSError:
                continue

    for sub in sorted(output_dir.iterdir(), reverse=True):
        if sub.is_dir() and not any(sub.iterdir()):
            try:
                sub.rmdir()
            except OSError:
                continue
    return removed


def _get_session_secret() -> bytes:
    """Obtiene una clave secreta estable en local para firmar tokens de sesión."""
    secret = (
        os.environ.get("ADMIN_PASSWORD")
        or os.environ.get("GEMINI_API_KEY")
        or "smartrebalance-zgz-local-session-key"
    )
    return secret.encode("utf-8")


def create_session_token(role: str, user: str) -> str:
    """Genera un token firmado 'role|user_encoded|firma' para persistir en st.query_params."""
    encoded_user = quote(user, safe="")
    payload = f"{role}|{encoded_user}"
    sig = hmac.new(_get_session_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{payload}|{sig}"


def verify_session_token(token: str) -> tuple[Optional[str], Optional[str]]:
    """Valida el token de URL y devuelve (role, user) si la firma es auténtica."""
    if not token or token.count("|") != 2:
        return None, None
    role, encoded_user, sig = token.split("|", 2)
    if role not in ("operator", "admin", "demo"):
        return None, None
    payload = f"{role}|{encoded_user}"
    expected_sig = hmac.new(_get_session_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    if not hmac.compare_digest(sig, expected_sig):
        return None, None
    return role, unquote(encoded_user)


def load_demo_manifest(demo_dir: Path = DEMO_DIR) -> Optional[dict[str, Any]]:
    """Carga data/demo/manifest.json con el índice de días y simulaciones."""
    manifest_path = demo_dir / "manifest.json"
    if not manifest_path.exists():
        return None
    try:
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_demo_scenario_artifacts(
    scenario: dict[str, Any],
    demo_dir: Path = DEMO_DIR,
) -> tuple[Optional[RoutePlan], Optional[str], Optional[Path], Optional[Path]]:
    """Carga el RoutePlan y el mapa HTML de un escenario concreto de data/demo/."""
    plan_rel = scenario.get("plan_file")
    if not plan_rel:
        return None, None, None, None

    plan_path = demo_dir / plan_rel
    if not plan_path.exists():
        return None, None, None, None

    try:
        plan = RoutePlan.model_validate_json(plan_path.read_text(encoding="utf-8"))
    except Exception:
        return None, None, None, None

    html_rel = scenario.get("html_file")
    html_path = (demo_dir / html_rel) if html_rel else plan_path.with_suffix(".html")
    map_html: Optional[str] = None
    if html_path.exists():
        map_html = html_path.read_text(encoding="utf-8")
    else:
        html_path = None

    return plan, map_html, plan_path, html_path


def load_demo_agent_decisions(demo_dir: Path = DEMO_DIR) -> list[dict[str, Any]]:
    """Carga el registro LLMOps aislado del paquete de demostración."""
    return load_jsonl_records(demo_dir / "demo_agent_decisions.jsonl")