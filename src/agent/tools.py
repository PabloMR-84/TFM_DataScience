"""Herramientas (@tool) de consulta de red Bizi y meteorología (Open-Meteo)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from langchain_core.tools import tool

from agent.schemas import WMO_CODES, ZARAGOZA_LAT, ZARAGOZA_LON

logger = logging.getLogger(__name__)


def build_agent_tools(predictions_path: Path) -> list[Any]:
    """Construye las herramientas del agente vinculadas a un parquet de predicciones."""
    df_cache: dict[str, pd.DataFrame] = {}

    def _load_predictions() -> pd.DataFrame:
        if "df" not in df_cache:
            if not predictions_path.exists():
                raise FileNotFoundError(f"No se encontró el parquet de predicciones: {predictions_path}")
            df = pd.read_parquet(predictions_path)
            df["timestamp"] = pd.to_datetime(df["timestamp"], utc=False)
            df_cache["df"] = df
        return df_cache["df"]

    @tool
    def consultar_estado_red_bizi(timestamp_iso: str) -> dict[str, Any]:
        """Consulta el estado agregado actual de las 276 estaciones Bizi y alertas LightGBM para un timestamp ISO."""
        try:
            df = _load_predictions()
            ts_target = pd.Timestamp(timestamp_iso)
            if df["timestamp"].dt.tz is not None and ts_target.tzinfo is None:
                ts_target = ts_target.tz_localize(df["timestamp"].dt.tz)
            elif df["timestamp"].dt.tz is None and ts_target.tzinfo is not None:
                ts_target = ts_target.tz_localize(None)

            ts_unicos = df["timestamp"].drop_duplicates()
            idx_nearest = (ts_unicos - ts_target).abs().idxmin()
            ts_real = ts_unicos.loc[idx_nearest]
            snap = df[df["timestamp"] == ts_real]

            total = len(snap)
            vacias_0 = int((snap["occupancy_pct"] == 0.0).sum())
            llenas_100 = int((snap["occupancy_pct"] >= 1.0).sum())
            crit_bajas = int((snap["occupancy_pct"] < 0.20).sum())
            crit_altas = int((snap["occupancy_pct"] > 0.80).sum())
            equilibradas = total - crit_bajas - crit_altas
            balance_index = round(equilibradas / total, 4) if total > 0 else 0.0

            res: dict[str, Any] = {
                "timestamp_consultado": str(ts_real),
                "hora": int(ts_real.hour),
                "estaciones_activas": total,
                "colapsadas_vacias_0pct": vacias_0,
                "colapsadas_llenas_100pct": llenas_100,
                "total_colapsadas_extremo": vacias_0 + llenas_100,
                "criticas_bajas_lt_20pct": crit_bajas,
                "criticas_altas_gt_80pct": crit_altas,
                "balance_index": balance_index,
                "ocupacion_media_red": round(float(snap["occupancy_pct"].mean()), 4),
            }

            for h in (1, 2, 3):
                col = f"pred_lgbm_{h}h"
                if col in snap.columns:
                    res[f"pred_{h}h_criticas_bajas"] = int((snap[col] < 0.20).sum())
                    res[f"pred_{h}h_criticas_altas"] = int((snap[col] > 0.80).sum())

            return res
        except Exception as exc:
            logger.error("Error consultando estado de red Bizi: %s", exc)
            return {"error": f"No se pudo leer el estado de la red: {exc}"}

    @tool
    def consultar_meteorologia_zaragoza(timestamp_iso: str) -> dict[str, Any]:
        """Consulta la meteorología de Zaragoza (lluvia, viento, rachas de cierzo) en Open-Meteo para las próximas 3 horas."""
        try:
            ts = datetime.fromisoformat(timestamp_iso)
            ahora = datetime.now(ts.tzinfo)
            es_historico = (ahora - ts) > timedelta(days=2)

            fecha_str = ts.strftime("%Y-%m-%d")
            url = (
                "https://archive-api.open-meteo.com/v1/archive"
                if es_historico
                else "https://api.open-meteo.com/v1/forecast"
            )
            params = {
                "latitude": ZARAGOZA_LAT,
                "longitude": ZARAGOZA_LON,
                "hourly": "temperature_2m,precipitation,wind_speed_10m,wind_gusts_10m,weather_code",
                "timezone": "Europe/Madrid",
                "start_date": fecha_str,
                "end_date": fecha_str,
            }
            resp = requests.get(url, params=params, timeout=10)
            resp.raise_for_status()
            hourly = resp.json()["hourly"]

            hora_idx = ts.hour
            slice_end = min(hora_idx + 3, len(hourly["time"]))

            precs = hourly["precipitation"][hora_idx:slice_end]
            vientos = hourly["wind_speed_10m"][hora_idx:slice_end]
            rachas = hourly["wind_gusts_10m"][hora_idx:slice_end]
            codes = hourly["weather_code"][hora_idx:slice_end]

            return {
                "fuente": "open-meteo-archive" if es_historico else "open-meteo-forecast",
                "temperatura_c_actual": hourly["temperature_2m"][hora_idx],
                "precipitacion_max_mm_h": round(max(precs), 2),
                "precipitacion_acumulada_3h_mm": round(sum(precs), 2),
                "viento_max_kmh": round(max(vientos), 1),
                "rachas_max_kmh": round(max(rachas), 1),
                "condiciones_proximas_3h": [WMO_CODES.get(int(c), f"Código {c}") for c in codes],
            }
        except Exception as exc:
            logger.warning("Fallo consultando Open-Meteo: %s", exc)
            return {"error": f"API meteorológica no disponible ({type(exc).__name__}): {exc}"}

    return [consultar_estado_red_bizi, consultar_meteorologia_zaragoza]