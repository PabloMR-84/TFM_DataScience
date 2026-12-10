"""Genera el paquete autocontenido data/demo/ con 12 simulaciones reales (2 días × 6 franjas)."""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from modeling.predict import run_batch_inference
from orchestration.dispatch import run_dispatch_cycle
from routing.config import DEFAULT_PREDICTIONS_PATH, ROOT_DIR as ROUTING_ROOT, TIMEZONE

DEMO_DIR: Path = ROUTING_ROOT / "data" / "demo"
GOLD_DIR: Path = ROUTING_ROOT / "data" / "gold"
MODEL_DIR: Path = ROUTING_ROOT / "models" / "lgbm_v1"
PROD_AGENT_LOG: Path = ROUTING_ROOT / "logs" / "agent_decisions.jsonl"

# 2 días × 6 franjas horarias (incluye cambios de turno, encadenamiento y 2 incidencias)
DEMO_DAYS_CONFIG: list[dict[str, Any]] = [
    {
        "day_id": "2026-12-04",
        "label": "Viernes 04-12-2026 · Laborable",
        "day_type": "WEEKDAY",
        "scenarios": [
            {
                "id": "2026-12-04_03h",
                "target_hour": 3,
                "label": "03:00 · Noche (salida de base)",
                "summary": "Turno Noche (3 uds.). Salida desde Base Cogullada y pre-posicionamiento nocturno.",
                "contexto_extra": "Noche tranquila y despejada sin incidencias. Se anticipa flujo pendular habitual hacia el centro a primera hora.",
                "has_incident": False,
                "reset_depot": True,
            },
            {
                "id": "2026-12-04_08h",
                "target_hour": 8,
                "label": "08:00 · Punta mañana (flota completa)",
                "summary": "Mañana Base + Refuerzo Mañana (6/6 uds.). Máxima demanda pendular.",
                "contexto_extra": "Sin incidencias especiales reportadas en Zaragoza.",
                "has_incident": False,
                "reset_depot": False,
            },
            {
                "id": "2026-12-04_11h",
                "target_hour": 11,
                "label": "11:00 · Media mañana",
                "summary": "6/6 unidades activas estabilizando campus universitarios y centro.",
                "contexto_extra": "Sin incidencias especiales reportadas en Zaragoza.",
                "has_incident": False,
                "reset_depot": False,
            },
            {
                "id": "2026-12-04_14h",
                "target_hour": 14,
                "label": "14:00 · Mediodía y relevo de tarde",
                "summary": "Solape de Refuerzo Mañana y turno de Tarde (6/6 uds.).",
                "contexto_extra": "Sin incidencias especiales reportadas en Zaragoza.",
                "has_incident": False,
                "reset_depot": False,
            },
            {
                "id": "2026-12-04_18h",
                "target_hour": 18,
                "label": "18:00 · Tarde (Incidencia: Cierzo y lluvia)",
                "summary": "Turno Tarde (4 uds.) bajo incidencia meteorológica adversa.",
                "contexto_extra": (
                    "Aviso amarillo por rachas fuertes de cierzo (>55 km/h) y lluvia moderada en Zaragoza. "
                    "Caída brusca de demanda y riesgo de acumulación repentina en ejes céntricos."
                ),
                "has_incident": True,
                "reset_depot": False,
            },
            {
                "id": "2026-12-04_21h",
                "target_hour": 21,
                "label": "21:00 · Cierre de tarde",
                "summary": "Turno Tarde (4 uds.). Último ciclo antes del relevo nocturno.",
                "contexto_extra": "Remite la lluvia y el viento. Retorno progresivo a operación normal.",
                "has_incident": False,
                "reset_depot": False,
            },
        ],
    },
    {
        "day_id": "2026-12-08",
        "label": "Martes 08-12-2026 · Festivo (Inmaculada)",
        "day_type": "WEEKEND",
        "scenarios": [
            {
                "id": "2026-12-08_04h",
                "target_hour": 4,
                "label": "04:00 · Noche festivo (salida de base)",
                "summary": "Turno Noche festivo (2/6 uds.). Máximo ahorro de flota (-44,4 % h-furgoneta).",
                "contexto_extra": "Madrugada festiva tranquila sin incidencias en Zaragoza.",
                "has_incident": False,
                "reset_depot": True,
            },
            {
                "id": "2026-12-08_09h",
                "target_hour": 9,
                "label": "09:00 · Mañana festivo",
                "summary": "Turno Mañana festivo (3/6 uds.) con 3 unidades en reserva.",
                "contexto_extra": "Sin incidencias especiales reportadas en Zaragoza.",
                "has_incident": False,
                "reset_depot": False,
            },
            {
                "id": "2026-12-08_12h",
                "target_hour": 12,
                "label": "12:00 · Mediodía festivo",
                "summary": "Turno Mañana festivo (3/6 uds.). Incremento de ocio en centro y ribera.",
                "contexto_extra": "Sin incidencias especiales reportadas en Zaragoza.",
                "has_incident": False,
                "reset_depot": False,
            },
            {
                "id": "2026-12-08_15h",
                "target_hour": 15,
                "label": "15:00 · Refuerzo de ocio",
                "summary": "Mañana + Refuerzo Ocio (5/6 uds.). Pico de movilidad festiva.",
                "contexto_extra": "Sin incidencias especiales reportadas en Zaragoza.",
                "has_incident": False,
                "reset_depot": False,
            },
            {
                "id": "2026-12-08_19h",
                "target_hour": 19,
                "label": "19:00 · Tarde-Noche (Incidencia: Evento centro)",
                "summary": "Refuerzo Ocio + Tarde-Noche (5/6 uds.) con corte urbano en el centro.",
                "contexto_extra": (
                    "Alta afluencia en el centro por iluminación navideña y corte de tráfico en "
                    "Paseo Independencia y entorno Plaza del Pilar. Saturación rápida en estaciones céntricas."
                ),
                "has_incident": True,
                "reset_depot": False,
            },
            {
                "id": "2026-12-08_22h",
                "target_hour": 22,
                "label": "22:00 · Noche festivo",
                "summary": "Turno Tarde-Noche (3/6 uds.). Reequilibrio tras el pico vespertino.",
                "contexto_extra": "Sin incidencias especiales reportadas en Zaragoza.",
                "has_incident": False,
                "reset_depot": False,
            },
        ],
    },
]


def _ensure_predictions_cover_dates(required_dates: list[str]) -> pd.Series:
    """Comprueba que predictions_lgbm.parquet cubre las fechas de demo; si no, regenera ventana."""
    def _read_ts() -> pd.Series:
        if not DEFAULT_PREDICTIONS_PATH.exists():
            return pd.Series(dtype="datetime64[ns]")
        df_ts = pd.read_parquet(DEFAULT_PREDICTIONS_PATH, columns=["timestamp"])
        ts = pd.to_datetime(df_ts["timestamp"], utc=False)
        return ts.dt.tz_localize(TIMEZONE) if ts.dt.tz is None else ts.dt.tz_convert(TIMEZONE)

    ts_series = _read_ts()
    available_dates = set(ts_series.dt.strftime("%Y-%m-%d").unique()) if not ts_series.empty else set()
    missing = [d for d in required_dates if d not in available_dates]

    if missing:
        print(f"[INFO] Faltan fechas {missing} en predictions_lgbm.parquet. Ejecutando inferencia (240h)...")
        run_batch_inference(
            gold_dir=GOLD_DIR,
            model_dir=MODEL_DIR,
            output_path=DEFAULT_PREDICTIONS_PATH,
            latest_only=False,
            last_hours=240,
        )
        ts_series = _read_ts()
        available_dates = set(ts_series.dt.strftime("%Y-%m-%d").unique()) if not ts_series.empty else set()
        still_missing = [d for d in required_dates if d not in available_dates]
        if still_missing:
            raise RuntimeError(
                f"No hay datos en data/gold/ para las fechas {still_missing}. "
                f"Fechas disponibles: {sorted(available_dates)[-10:]}"
            )

    return ts_series.drop_duplicates().sort_values().reset_index(drop=True)


def _pick_closest_timestamp(ts_series: pd.Series, day_id: str, target_hour: int) -> str:
    """Elige el timestamp real de predictions_lgbm.parquet más cercano a day_id HH:00."""
    target_dt = pd.Timestamp(f"{day_id} {target_hour:02d}:00:00", tz=TIMEZONE)
    same_day = ts_series[ts_series.dt.strftime("%Y-%m-%d") == day_id]
    if same_day.empty:
        raise ValueError(f"No existen timestamps para el día {day_id}.")
    diffs = (same_day - target_dt).abs()
    best_ts = same_day.loc[diffs.idxmin()]
    return best_ts.isoformat()


def main() -> None:
    required_dates = [d["day_id"] for d in DEMO_DAYS_CONFIG]
    ts_series = _ensure_predictions_cover_dates(required_dates)

    # Limpiar archivos internos de data/demo/ sin borrar carpetas bloqueadas por Drive
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    for item in sorted(DEMO_DIR.rglob("*"), reverse=True):
        try:
            if item.is_file() or item.is_symlink():
                item.unlink()
            elif item.is_dir():
                item.rmdir()
        except OSError:
            continue

    # Respaldar logs/agent_decisions.jsonl para no contaminar producción
    prod_log_existed = PROD_AGENT_LOG.exists()
    prod_log_backup = PROD_AGENT_LOG.read_text(encoding="utf-8") if prod_log_existed else ""
    demo_agent_lines: list[str] = []

    manifest: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "days": [],
    }

    try:
        for day_cfg in DEMO_DAYS_CONFIG:
            day_id = day_cfg["day_id"]
            day_entry: dict[str, Any] = {
                "day_id": day_id,
                "label": day_cfg["label"],
                "day_type": day_cfg["day_type"],
                "scenarios": [],
            }

            for scen in day_cfg["scenarios"]:
                ts_iso = _pick_closest_timestamp(ts_series, day_id, scen["target_hour"])
                print(f"\n>>> Generando escenario {scen['id']} ({ts_iso})...")

                prev_line_count = (
                    len(PROD_AGENT_LOG.read_text(encoding="utf-8").splitlines())
                    if PROD_AGENT_LOG.exists()
                    else 0
                )

                plan = run_dispatch_cycle(
                    output_dir=DEMO_DIR,
                    clean_output=False,
                    auto_confirm=True,
                    reset_depot=scen["reset_depot"],
                    return_to_base=False,
                    skip_etl=True,
                    skip_predict=True,
                    timestamp_iso=ts_iso,
                    tau_mode_override=None,
                    horizonte_override="+1h/+2h",
                    contexto_extra=scen["contexto_extra"],
                    generate_map=True,
                    use_shift_schedule=True,
                    enable_cascade=True,
                    trigger_type="DEMO_SIMULATION",
                    incident_reason=scen["contexto_extra"] if scen["has_incident"] else None,
                )

                # Capturar la decisión recién escrita por el agente LLM
                if PROD_AGENT_LOG.exists():
                    all_lines = PROD_AGENT_LOG.read_text(encoding="utf-8").splitlines()
                    if len(all_lines) > prev_line_count:
                        demo_agent_lines.extend(all_lines[prev_line_count:])

                day_dir = DEMO_DIR / pd.Timestamp(plan.timestamp_objetivo).strftime("%Y-%m-%d")
                plan_path = day_dir / f"{plan.plan_id}.json"
                html_path = day_dir / f"{plan.plan_id}.html"

                day_entry["scenarios"].append(
                    {
                        "id": scen["id"],
                        "label": scen["label"],
                        "summary": scen["summary"],
                        "timestamp_objetivo": plan.timestamp_objetivo,
                        "contexto_extra": scen["contexto_extra"],
                        "has_incident": scen["has_incident"],
                        "plan_file": plan_path.relative_to(DEMO_DIR).as_posix(),
                        "html_file": html_path.relative_to(DEMO_DIR).as_posix(),
                    }
                )

            manifest["days"].append(day_entry)

        # Guardar los registros LLMOps aislados de la demo y el manifest.json
        (DEMO_DIR / "demo_agent_decisions.jsonl").write_text(
            "\n".join(demo_agent_lines) + ("\n" if demo_agent_lines else ""),
            encoding="utf-8",
        )
        (DEMO_DIR / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"\n[OK] Paquete de demostración generado correctamente en: {DEMO_DIR}")

    finally:
        # Restaurar logs/agent_decisions.jsonl de producción a su estado original
        if prod_log_existed:
            PROD_AGENT_LOG.write_text(prod_log_backup, encoding="utf-8")
        elif PROD_AGENT_LOG.exists():
            PROD_AGENT_LOG.unlink()


if __name__ == "__main__":
    main()