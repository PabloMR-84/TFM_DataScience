"""Vista 3: Auditoría operativa (fleet_history), trazabilidad LLMOps y Model Card."""

from __future__ import annotations

from typing import Any, Optional

import pandas as pd
import plotly.express as px
import streamlit as st

REGIMEN_COLORS = {
    "REACTIVO": "#D62728",
    "HIBRIDO": "#F59E0B",
    "PREDICTIVO": "#10B981",
}


def render_audit_view(
    fleet_history: list[dict[str, Any]],
    agent_decisions: list[dict[str, Any]],
    model_metadata: Optional[dict[str, Any]],
) -> None:
    """Renderiza histórico de ciclos, métricas LLMOps y trazabilidad del modelo."""
    # --------------------------------------------------------------------------
    # 1. HISTÓRICO DE CICLOS DE DESPACHO (fleet_history.jsonl)
    # --------------------------------------------------------------------------
    st.subheader("Histórico operativo de ciclos (`fleet_history.jsonl`)")

    if not fleet_history:
        st.info("Todavía no hay ciclos registrados en `fleet_history.jsonl` para este entorno.")
    else:
        rows_hist = []
        for idx, rec in enumerate(fleet_history, start=1):
            k = rec.get("kpis", {})
            dist = float(k.get("total_distance_km", 0.0))
            bikes = int(k.get("total_bikes_moved", 0))
            rows_hist.append(
                {
                    "Ciclo": idx,
                    "Plan ID": rec.get("plan_id", ""),
                    "Timestamp objetivo": rec.get("timestamp_objetivo", ""),
                    "Origen": rec.get("start_mode", ""),
                    "Régimen": rec.get("regimen", ""),
                    "tau_mode": float(rec.get("tau_mode", 0.0)),
                    "Vans activas": int(k.get("active_vehicles", 0)),
                    "Paradas": int(k.get("total_stops", 0)),
                    "Bicis movidas": bikes,
                    "Distancia (km)": round(dist, 2),
                    "Eficiencia (bicis/km)": round(bikes / dist, 2) if dist > 0 else 0.0,
                    "Ruta máx. (min)": round(float(k.get("max_route_duration_min", 0.0)), 1),
                }
            )
        df_hist = pd.DataFrame(rows_hist)

        h1, h2, h3, h4 = st.columns(4)
        h1.metric("Ciclos registrados", f"{len(df_hist)}")
        h2.metric("Bicis acumuladas", f"{int(df_hist['Bicis movidas'].sum()):,}")
        h3.metric("Km acumulados", f"{df_hist['Distancia (km)'].sum():.1f} km")
        h4.metric("Eficiencia media", f"{df_hist['Eficiencia (bicis/km)'].mean():.2f} bicis/km")

        ch1, ch2 = st.columns(2)
        with ch1:
            fig_bikes = px.bar(
                df_hist,
                x="Plan ID",
                y="Bicis movidas",
                color="Régimen",
                color_discrete_map=REGIMEN_COLORS,
                title="Bicicletas movidas por ciclo",
            )
            fig_bikes.update_layout(height=320, margin=dict(l=20, r=20, t=40, b=20))
            st.plotly_chart(fig_bikes, use_container_width=True)

        with ch2:
            fig_eff = px.line(
                df_hist,
                x="Plan ID",
                y="Eficiencia (bicis/km)",
                markers=True,
                title="Evolución de eficiencia operativa (bicis / km)",
            )
            fig_eff.update_layout(height=320, margin=dict(l=20, r=20, t=40, b=20))
            st.plotly_chart(fig_eff, use_container_width=True)

        st.dataframe(df_hist.iloc[::-1], use_container_width=True, hide_index=True)

    st.divider()

    # --------------------------------------------------------------------------
    # 2. TRAZABILIDAD LLMOPS (logs/agent_decisions.jsonl)
    # --------------------------------------------------------------------------
    st.subheader("Auditoría LLMOps del agente autónomo (`logs/agent_decisions.jsonl`)")

    if not agent_decisions:
        st.info("No se encontraron registros en `logs/agent_decisions.jsonl`.")
    else:
        rows_ag = []
        for rec in agent_decisions:
            dec = rec.get("decision", {})
            rows_ag.append(
                {
                    "Registrado (UTC)": rec.get("logged_at_utc", "")[:19],
                    "Timestamp objetivo": rec.get("timestamp_objetivo", ""),
                    "Fuente": rec.get("fuente_decision", ""),
                    "tau_mode": float(dec.get("tau_mode", 0.0)),
                    "Régimen": dec.get("regimen", ""),
                    "Horizonte": dec.get("horizonte_prioritario", ""),
                    "Latencia (s)": float(rec.get("latencia_seg", 0.0)),
                    "Contexto": rec.get("contexto_extra", ""),
                    "Justificación": dec.get("justificacion", ""),
                }
            )
        df_ag = pd.DataFrame(rows_ag)

        fallback_rate = (df_ag["Fuente"] != "LLM_AGENT").mean() * 100.0
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Decisiones auditadas", f"{len(df_ag)}")
        a2.metric("τ medio", f"{df_ag['tau_mode'].mean():.2f}")
        a3.metric("Latencia media", f"{df_ag['Latencia (s)'].mean():.2f} s")
        a4.metric("Tasa de fallback", f"{fallback_rate:.1f} %")

        ag1, ag2 = st.columns([1.4, 1])
        with ag1:
            fig_tau = px.line(
                df_ag,
                x="Registrado (UTC)",
                y="tau_mode",
                markers=True,
                color="Régimen",
                color_discrete_map=REGIMEN_COLORS,
                title="Evolución de τ_mode decidido por el agente",
            )
            fig_tau.update_yaxes(range=[0.0, 1.05])
            fig_tau.update_layout(height=320, margin=dict(l=20, r=20, t=40, b=20))
            st.plotly_chart(fig_tau, use_container_width=True)

        with ag2:
            reg_counts = df_ag["Régimen"].value_counts().reset_index()
            reg_counts.columns = ["Régimen", "Decisiones"]
            fig_reg = px.pie(
                reg_counts,
                names="Régimen",
                values="Decisiones",
                color="Régimen",
                color_discrete_map=REGIMEN_COLORS,
                hole=0.45,
                title="Distribución de regímenes",
            )
            fig_reg.update_layout(height=320, margin=dict(l=20, r=20, t=40, b=20))
            st.plotly_chart(fig_reg, use_container_width=True)

        st.dataframe(
            df_ag.iloc[::-1][
                ["Registrado (UTC)", "Timestamp objetivo", "Fuente", "tau_mode", "Régimen", "Horizonte", "Latencia (s)", "Justificación"]
            ],
            use_container_width=True,
            hide_index=True,
        )

    st.divider()

    # --------------------------------------------------------------------------
    # 3. TRAZABILIDAD DEL MODELO PREDICTIVO (models/lgbm_v1/metadata.json)
    # --------------------------------------------------------------------------
    st.subheader("Trazabilidad del modelo LightGBM activo (`models/lgbm_v1/metadata.json`)")
    if model_metadata is None:
        st.warning("No se encontró `models/lgbm_v1/metadata.json`.")
    else:
        m1, m2, m3 = st.columns(3)
        m1.metric("Run ID", str(model_metadata.get("run_id", "-")))
        m2.metric("Filas entrenadas", f"{int(model_metadata.get('n_rows', 0)):,}")
        sha_map = model_metadata.get("data_sha256", {})
        gold_sha = sha_map.get("df_gold.parquet", "-") if isinstance(sha_map, dict) else str(sha_map)
        m3.metric("SHA-256 `df_gold`", f"{gold_sha[:12]}…")

        thresholds = model_metadata.get("saturation_alert_thresholds", {})
        if thresholds:
            st.caption(
                "**Umbrales calibrados de alerta de saturación:** "
                + " · ".join(f"`+{k}h`: **{float(v)*100:.1f} %**" for k, v in thresholds.items())
            )
        with st.expander("Ver `metadata.json` completo"):
            st.json(model_metadata)