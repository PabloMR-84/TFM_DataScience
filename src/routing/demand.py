"""Cálculo de demanda neta, umbrales calibrados y política adaptativa en 3 niveles."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from routing.config import (
    MIN_BIKES_MOVE,
    NUM_VEHICLES,
    OCCUPANCY_HIGH_THRESHOLD,
    OCCUPANCY_LOW_THRESHOLD,
    ROOT_DIR,
    SATURATION_ALERT_THRESHOLDS,
    SOFT_DONOR_MIN_BIKES_LEFT,
    SOFT_DONOR_MIN_OCCUPANCY,
    SOFT_DONOR_MIN_PRED_OCC,
    SOFT_DONOR_MIN_RECEIVER_BIKES,
    SOFT_DONOR_SUPPLY_PER_VAN,
    SOFT_DONOR_TARGET_OCC,
    TARGET_OCCUPANCY,
    VALLEY_HIGH_THRESHOLD,
    VALLEY_LOW_THRESHOLD,
    VALLEY_MIN_TIER1_STATIONS,
)

logger = logging.getLogger(__name__)

DEFAULT_METADATA_PATH: Path = ROOT_DIR / "models" / "lgbm_v1" / "metadata.json"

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


def _blend_predictions(
    df: pd.DataFrame,
    thresholds: dict[int, float],
    horizonte_prioritario: str,
) -> tuple[np.ndarray, float]:
    """Combina las predicciones de LightGBM según el horizonte prioritario."""
    weights = HORIZON_WEIGHT_MAP.get(horizonte_prioritario, HORIZON_WEIGHT_MAP["+1h/+2h"])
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

    return np.clip(pred_blend, 0.0, 1.0), sat_threshold_blend


def build_station_demands(
    df_predictions: pd.DataFrame,
    df_stations: pd.DataFrame,
    timestamp_iso: str,
    tau_mode: float,
    horizonte_prioritario: str = "+1h/+2h",
    metadata_path: Optional[Path] = DEFAULT_METADATA_PATH,
    min_bikes_move: int = MIN_BIKES_MOVE,
    num_active_vehicles: int = NUM_VEHICLES,
    enable_cascade: bool = True,
) -> tuple[pd.Timestamp, pd.DataFrame]:
    """Construye las estaciones candidatas aplicando la política adaptativa en 3 niveles.

    Nivel 1 (TIER_1_CRITICO): Estaciones bajo 20% o sobre el umbral calibrado de saturación.
    Nivel 2 (TIER_2_DONANTE_SUAVE): Si hay escasez de donantes Tier 1 frente a la demanda
            de reposición, habilita estaciones con ocupación >= 55% y sin riesgo de vaciado
            con drop_penalty reducido para que las furgonetas vacías puedan recargar.
    Nivel 3 (TIER_3_VALLE): Si existen menos de 30 estaciones críticas Tier 1 en la ciudad,
            activa pre-posicionamiento (+2h/+3h) y estrecha la banda neutra a [0.35, 0.65].
    """
    ts_real, snap = _select_nearest_snapshot(df_predictions, timestamp_iso)
    thresholds = load_saturation_thresholds(metadata_path)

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

    # 2. Combinación ponderada de predicciones (Nivel 1)
    pred_blend, sat_threshold_blend = _blend_predictions(df, thresholds, horizonte_prioritario)
    df["pred_occ_blend"] = pred_blend
    occ_real = df["occupancy_pct"].to_numpy(dtype=float)
    occ_eff = (1.0 - tau_mode) * occ_real + tau_mode * pred_blend
    df["occ_effective"] = occ_eff
    eff_high_th = (1.0 - tau_mode) * OCCUPANCY_HIGH_THRESHOLD + tau_mode * sat_threshold_blend

    cap = df["capacity"].to_numpy(dtype=float)
    bikes_avail = df["bikes_available"].to_numpy(dtype=int) if "bikes_available" in df.columns else np.rint(occ_real * cap).astype(int)
    anchors_free = df["anchors_free"].to_numpy(dtype=int) if "anchors_free" in df.columns else np.rint((1.0 - occ_real) * cap).astype(int)

    # --------------------------------------------------------------------------
    # NIVEL 1: TIER 1 CRÍTICO (estándar)
    # --------------------------------------------------------------------------
    is_donor_t1 = occ_eff > eff_high_th
    is_receiver_t1 = occ_eff < OCCUPANCY_LOW_THRESHOLD

    raw_delta = np.where(
        is_donor_t1 | is_receiver_t1,
        np.round((occ_eff - TARGET_OCCUPANCY) * cap),
        0.0,
    ).astype(int)

    # Límites físicos de seguridad
    max_pickup_t1 = np.maximum(bikes_avail - 2, 0)
    max_dropoff_t1 = np.maximum(anchors_free - 2, 0)
    raw_delta = np.where(raw_delta > 0, np.minimum(raw_delta, max_pickup_t1), raw_delta)
    raw_delta = np.where(raw_delta < 0, -np.minimum(np.abs(raw_delta), max_dropoff_t1), raw_delta)

    # Filtro mínimo de rentabilidad en Nivel 1
    raw_delta = np.where(np.abs(raw_delta) >= min_bikes_move, raw_delta, 0)
    demand_tier = np.where(raw_delta != 0, 1, 0)

    t1_stations_count = int((demand_tier == 1).sum())
    t1_pickup_bikes = int(raw_delta[raw_delta > 0].sum())
    t1_dropoff_bikes = int(np.abs(raw_delta[raw_delta < 0]).sum())

    # --------------------------------------------------------------------------
    # NIVEL 2: TIER 2 DONANTES SUAVES (rescate ante sequía de donantes)
    # --------------------------------------------------------------------------
    t2_added = 0
    if enable_cascade:
        min_supply_needed = max(60, int(num_active_vehicles) * SOFT_DONOR_SUPPLY_PER_VAN)
        if t1_dropoff_bikes >= SOFT_DONOR_MIN_RECEIVER_BIKES and t1_pickup_bikes < min_supply_needed:
            eligible_t2 = (
                (demand_tier == 0)
                & (occ_eff >= SOFT_DONOR_MIN_OCCUPANCY)
                & (occ_real >= SOFT_DONOR_MIN_OCCUPANCY)
                & (pred_blend >= SOFT_DONOR_MIN_PRED_OCC)
                & (bikes_avail >= SOFT_DONOR_MIN_BIKES_LEFT + min_bikes_move)
            )
            soft_qty = np.where(
                eligible_t2,
                np.minimum(
                    np.round((occ_eff - SOFT_DONOR_TARGET_OCC) * cap).astype(int),
                    np.maximum(bikes_avail - SOFT_DONOR_MIN_BIKES_LEFT, 0),
                ),
                0,
            )
            soft_qty = np.where(soft_qty >= min_bikes_move, soft_qty, 0)
            is_t2 = soft_qty > 0
            raw_delta = np.where(is_t2, soft_qty, raw_delta)
            demand_tier = np.where(is_t2, 2, demand_tier)
            t2_added = int(is_t2.sum())
            if t2_added > 0:
                logger.info(
                    "[Cascada Nivel 2] Sequía de donantes Tier 1 (%d bicis < %d umbral vs. %d demanda). "
                    "Activados %d donantes suaves (+%d bicis retirables).",
                    t1_pickup_bikes,
                    min_supply_needed,
                    t1_dropoff_bikes,
                    t2_added,
                    int(soft_qty[is_t2].sum()),
                )

    # --------------------------------------------------------------------------
    # NIVEL 3: MODO VALLE (pre-posicionamiento +2h/+3h y banda [0.35, 0.65])
    # --------------------------------------------------------------------------
    t3_added = 0
    if enable_cascade and t1_stations_count < VALLEY_MIN_TIER1_STATIONS:
        pred_long, _ = _blend_predictions(df, thresholds, "+2h/+3h")
        tau_valley = max(tau_mode, 0.75)
        occ_valley = (1.0 - tau_valley) * occ_real + tau_valley * pred_long

        is_valley_donor = (demand_tier == 0) & (occ_valley > VALLEY_HIGH_THRESHOLD)
        is_valley_receiver = (demand_tier == 0) & (occ_valley < VALLEY_LOW_THRESHOLD)

        valley_delta = np.where(
            is_valley_donor | is_valley_receiver,
            np.round((occ_valley - TARGET_OCCUPANCY) * cap).astype(int),
            0,
        )
        valley_delta = np.where(valley_delta > 0, np.minimum(valley_delta, np.maximum(bikes_avail - 4, 0)), valley_delta)
        valley_delta = np.where(valley_delta < 0, -np.minimum(np.abs(valley_delta), np.maximum(anchors_free - 4, 0)), valley_delta)
        valley_delta = np.where(np.abs(valley_delta) >= min_bikes_move, valley_delta, 0)

        is_t3 = valley_delta != 0
        raw_delta = np.where(is_t3, valley_delta, raw_delta)
        demand_tier = np.where(is_t3, 3, demand_tier)
        t3_added = int(is_t3.sum())
        if t3_added > 0:
            logger.info(
                "[Cascada Nivel 3] Modo Valle activado (%d críticas Tier 1 < %d). "
                "Añadidas %d estaciones de ajuste fino [%.2f, %.2f] (+2h/+3h).",
                t1_stations_count,
                VALLEY_MIN_TIER1_STATIONS,
                t3_added,
                VALLEY_LOW_THRESHOLD,
                VALLEY_HIGH_THRESHOLD,
            )

    df["net_demand"] = raw_delta
    df["bikes_quantity"] = np.abs(raw_delta)
    df["demand_tier"] = demand_tier
    df["tier_label"] = np.select(
        [demand_tier == 1, demand_tier == 2, demand_tier == 3],
        ["TIER_1_CRITICO", "TIER_2_DONANTE_SUAVE", "TIER_3_VALLE"],
        default="NONE",
    )
    df["action"] = np.where(raw_delta > 0, "PICKUP", np.where(raw_delta < 0, "DROPOFF", "NONE"))

    candidates = df[df["demand_tier"] > 0].copy()

    # 4. Jerarquía estricta de drop_penalty (segundos equivalentes)
    #    Tier 1 (~22.000 - 60.000s) >> Tier 2/3 (~4.500 - 11.000s)
    crit_series = _compute_causal_criticality(df_predictions, ts_real)
    candidates["causal_criticality"] = candidates["station_id"].map(crit_series).fillna(0.25)

    severity_t1 = np.where(
        candidates["net_demand"] > 0,
        np.clip((candidates["occ_effective"] - eff_high_th) / max(1.0 - eff_high_th, 0.05), 0.0, 1.0),
        np.clip((OCCUPANCY_LOW_THRESHOLD - candidates["occ_effective"]) / OCCUPANCY_LOW_THRESHOLD, 0.0, 1.0),
    )
    penalty_t1 = (
        18_000
        + candidates["bikes_quantity"].to_numpy(dtype=float) * 1_500
        + severity_t1 * 12_000
        + candidates["causal_criticality"].to_numpy(dtype=float) * 8_000
    )

    # Penalización secundaria: suficiente para justificar recargar una van vacía y rescatar Tier 1,
    # pero siempre inferior a cualquier estación crítica real de Tier 1.
    penalty_secondary = (
        4_500
        + candidates["bikes_quantity"].to_numpy(dtype=float) * 450
        + candidates["causal_criticality"].to_numpy(dtype=float) * 1_500
    )

    candidates["drop_penalty"] = np.where(
        candidates["demand_tier"] == 1,
        penalty_t1,
        penalty_secondary,
    ).astype(int)

    candidates = candidates.sort_values(["demand_tier", "drop_penalty"], ascending=[True, False]).reset_index(drop=True)
    logger.info(
        "Candidatas en %s (tau=%.2f, %s): %d estaciones "
        "[T1=%d, T2_suave=%d, T3_valle=%d | PICKUP=%d, DROPOFF=%d].",
        ts_real,
        tau_mode,
        horizonte_prioritario,
        len(candidates),
        int((candidates["demand_tier"] == 1).sum()),
        t2_added,
        t3_added,
        int((candidates["action"] == "PICKUP").sum()),
        int((candidates["action"] == "DROPOFF").sum()),
    )
    return ts_real, candidates