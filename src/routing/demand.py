"""Cálculo de demanda neta, umbrales calibrados y criticidad por estación."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from routing.config import (
    MIN_BIKES_MOVE,
    OCCUPANCY_HIGH_THRESHOLD,
    OCCUPANCY_LOW_THRESHOLD,
    ROOT_DIR,
    SATURATION_ALERT_THRESHOLDS,
    TARGET_OCCUPANCY,
)

logger = logging.getLogger(__name__)

DEFAULT_METADATA_PATH: Path = ROOT_DIR / "models" / "lgbm_v1" / "metadata.json"

# Ponderación de horizontes según la recomendación del agente LLM
HORIZON_WEIGHT_MAP: dict[str, dict[int, float]] = {
    "+1h": {1: 1.00, 2: 0.00, 3: 0.00},
    "+1h/+2h": {1: 0.60, 2: 0.40, 3: 0.00},
    "+2h": {1: 0.00, 2: 1.00, 3: 0.00},
    "+2h/+3h": {1: 0.00, 2: 0.60, 3: 0.40},
}


def load_saturation_thresholds(
    metadata_path: Optional[Path] = DEFAULT_METADATA_PATH,
) -> dict[int, float]:
    """Carga los umbrales calibrados desde metadata.json o usa los de respaldo."""
    thresholds = dict(SATURATION_ALERT_THRESHOLDS)
    if metadata_path is None or not metadata_path.exists():
        logger.warning(
            "No se encontró %s. Usando umbrales de saturación de respaldo: %s",
            metadata_path,
            thresholds,
        )
        return thresholds

    try:
        with metadata_path.open("r", encoding="utf-8") as f:
            meta = json.load(f)
        occ_meta = meta.get("occupancy_thresholds", {})
        cal_map = occ_meta.get("saturation_alert_by_horizon", {})
        for h in (1, 2, 3):
            for key in (str(h), f"{h}h", f"+{h}h"):
                if key in cal_map:
                    thresholds[h] = float(cal_map[key])
                    break
        logger.info("Umbrales de saturación cargados desde metadata.json: %s", thresholds)
    except Exception as exc:
        logger.warning("Error leyendo umbrales de metadata.json (%s). Usando respaldo.", exc)

    return thresholds


def _select_nearest_snapshot(
    df_predictions: pd.DataFrame,
    timestamp_iso: str,
) -> tuple[pd.Timestamp, pd.DataFrame]:
    """Selecciona el instante disponible más cercano al timestamp objetivo."""
    df = df_predictions.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=False)

    ts_target = pd.Timestamp(timestamp_iso)
    if df["timestamp"].dt.tz is not None and ts_target.tzinfo is None:
        ts_target = ts_target.tz_localize(df["timestamp"].dt.tz)
    elif df["timestamp"].dt.tz is None and ts_target.tzinfo is not None:
        ts_target = ts_target.tz_localize(None)

    ts_unicos = df["timestamp"].drop_duplicates()
    idx_nearest = (ts_unicos - ts_target).abs().idxmin()
    ts_real = pd.Timestamp(ts_unicos.loc[idx_nearest])
    snap = df[df["timestamp"] == ts_real].copy()
    return ts_real, snap


def _compute_causal_criticality(
    df_predictions: pd.DataFrame,
    ts_real: pd.Timestamp,
) -> pd.Series:
    """Calcula la criticidad histórica estrictamente causal (timestamp < ts_real)."""
    ts_col = pd.to_datetime(df_predictions["timestamp"], utc=False)
    hist = df_predictions[ts_col < ts_real]
    if hist.empty:
        return pd.Series(dtype=float)

    is_critical = (
        (hist["occupancy_pct"] < OCCUPANCY_LOW_THRESHOLD)
        | (hist["occupancy_pct"] > OCCUPANCY_HIGH_THRESHOLD)
    ).astype(float)
    return is_critical.groupby(hist["station_id"]).mean()


def build_station_demands(
    df_predictions: pd.DataFrame,
    df_stations: pd.DataFrame,
    timestamp_iso: str,
    tau_mode: float,
    horizonte_prioritario: str = "+1h/+2h",
    metadata_path: Optional[Path] = DEFAULT_METADATA_PATH,
    min_bikes_move: int = MIN_BIKES_MOVE,
) -> tuple[pd.Timestamp, pd.DataFrame]:
    """Construye la tabla de estaciones candidatas con demanda neta y drop_penalty.

    Convención de signo para `net_demand`:
    - Positivo (+k): PICKUP (retirar k bicis de estación saturada -> sube carga de furgoneta).
    - Negativo (-k): DROPOFF (reponer k bicis en estación vacía -> baja carga de furgoneta).
    """
    ts_real, snap = _select_nearest_snapshot(df_predictions, timestamp_iso)
    thresholds = load_saturation_thresholds(metadata_path)
    weights = HORIZON_WEIGHT_MAP.get(horizonte_prioritario, HORIZON_WEIGHT_MAP["+1h/+2h"])

    # Cruce con metadatos estáticos de estaciones
    st_cols = [c for c in ["station_id", "name", "latitude", "longitude", "capacity"] if c in df_stations.columns]
    df = snap.merge(
        df_stations[st_cols].drop_duplicates(subset=["station_id"]),
        on="station_id",
        how="inner",
        suffixes=("", "_dim"),
    )

    if "capacity" not in df.columns and "capacity_dim" in df.columns:
        df["capacity"] = df["capacity_dim"]
    df["capacity"] = pd.to_numeric(df["capacity"], errors="coerce").fillna(20).astype(int)
    df["name"] = df.get("name", df["station_id"].astype(str)).fillna(df["station_id"].astype(str))

    # 1. Exclusión de estaciones offline (0 bicis y 0 anclajes libres)
    if {"bikes_available", "anchors_free"}.issubset(df.columns):
        is_offline = (df["bikes_available"] == 0) & (df["anchors_free"] == 0)
        n_offline = int(is_offline.sum())
        if n_offline > 0:
            logger.info("Excluidas %d estaciones offline en %s.", n_offline, ts_real)
            df = df[~is_offline].copy()

    # 2. Combinación ponderada de predicciones según horizonte prioritario
    pred_blend = np.zeros(len(df), dtype=float)
    sat_threshold_blend = 0.0
    total_w = 0.0
    for h, w in weights.items():
        col = f"pred_lgbm_{h}h"
        if w > 0 and col in df.columns:
            pred_blend += w * df[col].to_numpy(dtype=float)
            sat_threshold_blend += w * thresholds[h]
            total_w += w

    if total_w > 0:
        pred_blend /= total_w
        sat_threshold_blend /= total_w
    else:
        pred_blend = df["occupancy_pct"].to_numpy(dtype=float)
        sat_threshold_blend = OCCUPANCY_HIGH_THRESHOLD

    df["pred_occ_blend"] = np.clip(pred_blend, 0.0, 1.0)
    df["occ_effective"] = (
        (1.0 - tau_mode) * df["occupancy_pct"].to_numpy(dtype=float)
        + tau_mode * df["pred_occ_blend"].to_numpy(dtype=float)
    )

    # Umbral de saturación efectivo interpolado entre 0.80 (real) y el calibrado (predicho)
    eff_high_th = (1.0 - tau_mode) * OCCUPANCY_HIGH_THRESHOLD + tau_mode * sat_threshold_blend

    # 3. Clasificación de estaciones donantes (PICKUP) y receptoras (DROPOFF)
    occ_eff = df["occ_effective"].to_numpy(dtype=float)
    cap = df["capacity"].to_numpy(dtype=float)

    is_donor = occ_eff > eff_high_th
    is_receiver = occ_eff < OCCUPANCY_LOW_THRESHOLD

    raw_delta = np.where(
        is_donor | is_receiver,
        np.round((occ_eff - TARGET_OCCUPANCY) * cap),
        0.0,
    ).astype(int)

    # Refuerzo de seguridad: no retirar más bicis de las disponibles ni reponer más huecos de los libres
    if "bikes_available" in df.columns:
        max_pickup = np.maximum(df["bikes_available"].to_numpy(dtype=int) - 2, 0)
        raw_delta = np.where(raw_delta > 0, np.minimum(raw_delta, max_pickup), raw_delta)
    if "anchors_free" in df.columns:
        max_dropoff = np.maximum(df["anchors_free"].to_numpy(dtype=int) - 2, 0)
        raw_delta = np.where(raw_delta < 0, -np.minimum(np.abs(raw_delta), max_dropoff), raw_delta)

    df["net_demand"] = raw_delta
    df["bikes_quantity"] = df["net_demand"].abs()
    df["action"] = np.where(df["net_demand"] > 0, "PICKUP", np.where(df["net_demand"] < 0, "DROPOFF", "NONE"))

    # Filtro de rentabilidad mínima (>= 3 bicicletas)
    candidates = df[df["bikes_quantity"] >= min_bikes_move].copy()

    # 4. Criticidad histórica causal + severidad instantánea -> drop_penalty (segundos equivalentes)
    crit_series = _compute_causal_criticality(df_predictions, ts_real)
    candidates["causal_criticality"] = candidates["station_id"].map(crit_series).fillna(0.25)

    severity = np.where(
        candidates["net_demand"] > 0,
        np.clip((candidates["occ_effective"] - eff_high_th) / max(1.0 - eff_high_th, 0.05), 0.0, 1.0),
        np.clip((OCCUPANCY_LOW_THRESHOLD - candidates["occ_effective"]) / OCCUPANCY_LOW_THRESHOLD, 0.0, 1.0),
    )
    # Penalización alta por omitir una estación (en segundos equivalentes de coste)
    # Prioriza extremos (0% / 100%), mayor volumen de bicis y mayor criticidad histórica
    candidates["drop_penalty"] = (
        18_000
        + candidates["bikes_quantity"].to_numpy(dtype=float) * 1_500
        + severity * 12_000
        + candidates["causal_criticality"].to_numpy(dtype=float) * 8_000
    ).astype(int)

    candidates = candidates.sort_values("drop_penalty", ascending=False).reset_index(drop=True)
    logger.info(
        "Candidatas en %s (tau=%.2f, %s): %d estaciones (%d PICKUP, %d DROPOFF).",
        ts_real,
        tau_mode,
        horizonte_prioritario,
        len(candidates),
        int((candidates["action"] == "PICKUP").sum()),
        int((candidates["action"] == "DROPOFF").sum()),
    )
    return ts_real, candidates