"""Vista 4 (Administrador): Auditoría operativa, LLMOps y trazabilidad MLOps."""

from __future__ import annotations

import html
import json
from datetime import datetime
from typing import Any, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

REGIME_COLORS: dict[str, str] = {
    "REACTIVO": "#DC2626",
    "HIBRIDO": "#D97706",
    "PREDICTIVO": "#0F766E",
}


def _fmt_ts(ts_raw: Any) -> str:
    """Formatea un timestamp ISO a DD-MM-YYYY HH:MM."""
    if not ts_raw:
        return "—"
    txt = str(ts_raw)
    try:
        dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
        return dt.strftime("%d-%m-%Y %H:%M")
    except ValueError:
        return txt[:16].replace("T", " ")


def _truncate_text(text: Any, max_len: int = 58) -> str:
    """Recorta textos largos respetando palabras y añadiendo puntos suspensivos."""
    s = str(text or "—").strip()
    if len(s) <= max_len:
        return s
    cut = s[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ·,;:-")
    return f"{cut}…" if cut else f"{s[: max_len - 1]}…"


def _render_kpi_card(
    label: str,
    value: str,
    pill: str,
    pill_bg: str = "rgba(13, 148, 136, 0.12)",
    pill_fg: str = "#0F766E",
    value_size: str = "1.9rem",
) -> None:
    """Renderiza una tarjeta KPI homogénea con el sistema visual v0.6.3."""
    st.markdown(
        f"""
        <div class="kpi-card" style="overflow: hidden; padding: 0.75rem 0.55rem;">
            <div class="kpi-card-label">{label}</div>
            <div class="kpi-card-value" style="font-size: {value_size}; max-width: 100%; overflow: hidden; text-overflow: ellipsis;">
                {value}
            </div>
            <div class="kpi-card-pill-wrap" style="max-width: 100%;">
                <span class="kpi-card-pill" style="
                    background-color: {pill_bg};
                    color: {pill_fg};
                    font-size: 0.76rem;
                    padding: 0.16rem 0.55rem;
                    white-space: normal;
                    line-height: 1.25;
                    max-width: 100%;
                ">
                    {pill}
                </span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


@st.dialog("Registro cronológico de ciclos", width="large")
def _show_expanded_fleet_history_dialog(df_full: pd.DataFrame) -> None:
    """Muestra el histórico de ciclos completo con despliegue al pasar el ratón."""
    st.caption(
        "Pasa el ratón sobre los textos con icono **ⓘ** en *Plan ID* o *Incidencia* para verlos completos."
    )
    expand_limits = {
        "Plan ID": 18,
        "Incidencia": 36,
    }

    headers_html = "".join(
        f"<th>{html.escape(str(col))}</th>" for col in df_full.columns
    )
    rows_html_parts: list[str] = []
    for _, row in df_full.iterrows():
        cells: list[str] = []
        for col in df_full.columns:
            raw_val = "—" if pd.isna(row[col]) else str(row[col])
            limit = expand_limits.get(col)
            if limit and len(raw_val) > limit:
                short_txt = html.escape(_truncate_text(raw_val, limit))
                full_txt = html.escape(raw_val)
                cell_html = (
                    f'<td class="long-col">'
                    f'<span class="hist-expand">'
                    f'<span class="hist-short">{short_txt} <span class="hist-info">ⓘ</span></span>'
                    f'<span class="hist-full">{full_txt}</span>'
                    f"</span>"
                    f"</td>"
                )
            else:
                cell_html = f"<td>{html.escape(raw_val)}</td>"
            cells.append(cell_html)
        rows_html_parts.append(f"<tr>{''.join(cells)}</tr>")

    table_html = f"""
    <style>
    .hist-table-wrap {{
        max-height: 540px;
        overflow: auto;
        border: 1px solid rgba(156, 163, 175, 0.28);
        border-radius: 10px;
    }}
    .hist-table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 0.83rem;
    }}
    .hist-table thead th {{
        position: sticky;
        top: 0;
        background: {"#152026" if st.session_state.get("ui_theme") == "dark" else "#F9FAFB"};
        color: {"#E2E8F0" if st.session_state.get("ui_theme") == "dark" else "#4B5563"};
        font-weight: 600;
        text-align: left;
        padding: 9px 11px;
        border-bottom: 1px solid rgba(156, 163, 175, 0.35);
        white-space: nowrap;
        z-index: 2;
    }}
    .hist-table tbody td {{
        padding: 8px 11px;
        border-bottom: 1px solid rgba(156, 163, 175, 0.18);
        vertical-align: top;
        white-space: nowrap;
        background: {"#0F181C" if st.session_state.get("ui_theme") == "dark" else "transparent"};
        color: {"#E2E8F0" if st.session_state.get("ui_theme") == "dark" else "inherit"};
    }}
    .hist-table tbody tr:hover {{
        background: rgba(156, 163, 175, 0.06);
    }}
    .hist-table tbody td.long-col {{
        white-space: normal;
        min-width: 175px;
        max-width: 300px;
    }}
    .hist-expand {{
        display: inline-block;
        cursor: default;
        line-height: 1.38;
    }}
    .hist-expand .hist-info {{
        color: #B45309;
        font-weight: 600;
        margin-left: 2px;
    }}
    .hist-expand .hist-full {{
        display: none;
        padding: 0.35rem 0.5rem;
        border-radius: 8px;
        background: rgba(180, 83, 9, 0.08);
        color: inherit;
        word-break: break-all;
    }}
    .hist-expand:hover .hist-short {{
        display: none;
    }}
    .hist-expand:hover .hist-full {{
        display: block;
    }}
    </style>
    <div class="hist-table-wrap">
        <table class="hist-table">
            <thead><tr>{headers_html}</tr></thead>
            <tbody>{"".join(rows_html_parts)}</tbody>
        </table>
    </div>
    """
    st.markdown(table_html, unsafe_allow_html=True)


def _render_fleet_history_tab(fleet_history: list[dict[str, Any]]) -> None:
    """Sub-vista 1: Histórico acumulado de despliegues (fleet_history.jsonl)."""
    if not fleet_history:
        st.info(
            "Aún no hay ciclos registrados en `fleet_history.jsonl` para el entorno activo. "
            "Genera un despliegue desde la barra lateral para comenzar la traza."
        )
        return

    rows: list[dict[str, Any]] = []
    for rec in fleet_history:
        kpis = rec.get("kpis", {}) if isinstance(rec.get("kpis"), dict) else {}
        pickups = int(kpis.get("total_pickups", 0))
        dropoffs = int(kpis.get("total_dropoffs", 0))
        bikes_moved = max(pickups, dropoffs) if (pickups or dropoffs) else int(kpis.get("total_bikes_moved", 0))
        dist_km = float(kpis.get("total_distance_km", 0.0))
        eff = round(bikes_moved / dist_km, 2) if dist_km > 0 else 0.0

        rows.append(
            {
                "Despachado (UTC)": _fmt_ts(rec.get("dispatched_at_utc")),
                "Corte operativo": _fmt_ts(rec.get("timestamp_objetivo")),
                "Plan ID": str(rec.get("plan_id", "—")),
                "Origen": "Base Cogullada" if rec.get("start_mode") == "depot" else "En calle (encadenado)",
                "Régimen": str(rec.get("regimen", "—")).upper(),
                "τ_mode": round(float(rec.get("tau_mode", 0.5)), 2),
                "Furgonetas": int(kpis.get("active_vehicles", 0)),
                "Paradas": int(kpis.get("total_stops", 0)),
                "Recogidas": pickups,
                "Reposiciones": dropoffs,
                "Bicis movidas": bikes_moved,
                "Distancia (km)": round(dist_km, 2),
                "Eficiencia (bicis/km)": eff,
                "Incidencia": str(rec.get("incident_reason") or "—"),
            }
        )

    df_hist = pd.DataFrame(rows)
    total_cycles = len(df_hist)
    total_bikes = int(df_hist["Bicis movidas"].sum())
    total_km = float(df_hist["Distancia (km)"].sum())
    avg_eff = (total_bikes / total_km) if total_km > 0 else 0.0
    avg_stops = float(df_hist["Paradas"].mean())

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        _render_kpi_card(
            "Ciclos ejecutados",
            f"{total_cycles}",
            f"Último: {df_hist['Corte operativo'].iloc[-1]}",
        )
    with c2:
        _render_kpi_card(
            "Bicis rebalanceadas",
            f"{total_bikes:,}".replace(",", "."),
            f"Media: {total_bikes / total_cycles:.1f} bicis/ciclo",
        )
    with c3:
        _render_kpi_card(
            "Distancia acumulada",
            f"{total_km:.1f} km",
            f"Media: {avg_stops:.1f} paradas/ciclo",
        )
    with c4:
        _render_kpi_card(
            "Eficiencia logística",
            f"{avg_eff:.2f}",
            "bicis movidas / km recorrido",
            pill_bg="rgba(37, 99, 235, 0.12)",
            pill_fg="#1D4ED8",
        )

    st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)

    df_plot = df_hist.copy()
    df_plot["Ciclo"] = [f"#{i + 1}" for i in range(len(df_plot))]
    max_bikes = int(df_plot["Bicis movidas"].max()) if not df_plot.empty else 10
    custom_eff_hover = list(
        zip(
            df_plot["Ciclo"],
            df_plot["Corte operativo"],
            df_plot["Bicis movidas"],
            df_plot["Distancia (km)"],
        )
    )

    g1, g2 = st.columns(2)
    with g1:
        st.markdown("#### Volumen de bicicletas por ciclo")
        fig_bikes = px.bar(
            df_plot,
            x="Ciclo",
            y="Bicis movidas",
            color="Régimen",
            color_discrete_map=REGIME_COLORS,
            text="Bicis movidas",
            custom_data=["Corte operativo", "Régimen", "Paradas", "Distancia (km)"],
        )
        fig_bikes.update_traces(
            textposition="outside",
            textfont=dict(size=11),
            cliponaxis=False,
            hovertemplate=(
                "<b>Ciclo %{x}</b> · %{customdata[0]}<br>"
                "Bicis movidas: <b>%{y}</b> (%{customdata[1]})<br>"
                "Paradas: %{customdata[2]} · Distancia: %{customdata[3]:.1f} km<extra></extra>"
            ),
        )
        fig_bikes.update_layout(
            height=350,
            margin=dict(l=56, r=16, t=18, b=85),
            xaxis=dict(
                title="Secuencia de ciclos",
                title_standoff=10,
                automargin=False,
                showgrid=False,
                tickangle=0,
                nticks=10,
            ),
            yaxis=dict(
                title="Bicis",
                title_standoff=10,
                automargin=True,
                range=[0, max(10, int(max_bikes * 1.18))],
                gridcolor="rgba(156, 163, 175, 0.16)",
                zeroline=False,
            ),
            legend=dict(
                title="",
                orientation="h",
                yanchor="top",
                y=-0.32,
                xanchor="center",
                x=0.5,
                font=dict(size=12),
            ),
            font=dict(color="#E2E8F0" if st.session_state.get("ui_theme") == "dark" else "#1F2937"),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_bikes, use_container_width=True, theme=None)

    with g2:
        st.markdown("#### Evolución de eficiencia (bicis / km)")
        fig_eff = go.Figure()
        fig_eff.add_hline(
            y=avg_eff,
            line_dash="dot",
            line_width=1.4,
            line_color="rgba(107, 114, 128, 0.65)",
        )
        fig_eff.add_trace(
            go.Scatter(
                x=df_plot["Ciclo"],
                y=df_plot["Eficiencia (bicis/km)"],
                mode="lines+markers",
                line=dict(color="#0F766E", width=2.4),
                marker=dict(
                    size=8.5,
                    color="#0F766E",
                    line=dict(width=1.2, color="#FFFFFF"),
                ),
                fill="tozeroy",
                fillcolor="rgba(13, 148, 136, 0.07)",
                customdata=custom_eff_hover,
                hovertemplate=(
                    "<b>Ciclo %{customdata[0]}</b> · %{customdata[1]}<br>"
                    "Eficiencia: <b>%{y:.2f} bicis/km</b><br>"
                    "%{customdata[2]} bicis en %{customdata[3]:.1f} km<extra></extra>"
                ),
                name="Eficiencia por ciclo",
            )
        )
        fig_eff.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="lines",
                line=dict(color="rgba(107, 114, 128, 0.75)", width=1.6, dash="dot"),
                name=f"Media global ({avg_eff:.2f})",
                hoverinfo="skip",
            )
        )
        max_eff = float(df_plot["Eficiencia (bicis/km)"].max()) if not df_plot.empty else 1.5
        fig_eff.update_layout(
            height=350,
            margin=dict(l=56, r=16, t=18, b=85),
            xaxis=dict(
                title="Secuencia de ciclos",
                title_standoff=10,
                automargin=False,
                showgrid=False,
                tickangle=0,
                nticks=10,
            ),
            yaxis=dict(
                title="Bicis / km",
                title_standoff=10,
                automargin=True,
                range=[0, max(1.0, round(max_eff * 1.18, 2))],
                gridcolor="rgba(156, 163, 175, 0.16)",
                zeroline=False,
            ),
            showlegend=True,
            legend=dict(
                title="",
                orientation="h",
                yanchor="top",
                y=-0.32,
                xanchor="center",
                x=0.5,
                font=dict(size=12),
            ),
            font=dict(color="#E2E8F0" if st.session_state.get("ui_theme") == "dark" else "#1F2937"),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_eff, use_container_width=True, theme=None)

    st.markdown(
        '<hr style="margin: 1.1rem 0 0.75rem 0; border: none; '
        'border-top: 1px solid rgba(156, 163, 175, 0.32);" />',
        unsafe_allow_html=True,
    )

    df_hist_desc = df_hist.iloc[::-1].reset_index(drop=True)
    head_col, exp_col, dl_col = st.columns([3.1, 1.15, 1.35], vertical_alignment="bottom")
    head_col.markdown("#### Registro cronológico de ciclos")
    if exp_col.button(
        "⛶ Ampliar tabla",
        key="btn_audit_expand_fleet_hist",
        use_container_width=True,
    ):
        _show_expanded_fleet_history_dialog(df_hist_desc)
    dl_col.download_button(
        label="📥 Exportar histórico (.csv)",
        data=df_hist_desc.to_csv(index=False).encode("utf-8"),
        file_name="auditoria_historico_flota.csv",
        mime="text/csv",
        use_container_width=True,
    )

    df_hist_preview = df_hist_desc.copy()
    for col_name, max_chars in (
        ("Plan ID", 18),
        ("Incidencia", 36),
    ):
        if col_name in df_hist_preview.columns:
            df_hist_preview[col_name] = df_hist_preview[col_name].apply(
                lambda v, m=max_chars: _truncate_text(v, m)
            )
    st.dataframe(df_hist_preview, use_container_width=True, hide_index=True)


@st.dialog("Traza auditable de decisiones del Agente τ", width="large")
def _show_expanded_llmops_dialog(df_full: pd.DataFrame) -> None:
    """Muestra la tabla completa de auditoría LLMOps con despliegue al pasar el ratón."""
    st.caption(
        "Pasa el ratón sobre los textos con icono **ⓘ** en *Factores clave*, *Contexto* o *Justificación* para leerlos completos."
    )
    expand_limits = {
        "Factores clave": 46,
        "Contexto": 36,
        "Justificación": 52,
    }

    headers_html = "".join(
        f"<th>{html.escape(str(col))}</th>" for col in df_full.columns
    )
    rows_html_parts: list[str] = []
    for _, row in df_full.iterrows():
        cells: list[str] = []
        for col in df_full.columns:
            raw_val = "—" if pd.isna(row[col]) else str(row[col])
            limit = expand_limits.get(col)
            if limit and len(raw_val) > limit:
                short_txt = html.escape(_truncate_text(raw_val, limit))
                full_txt = html.escape(raw_val)
                cell_html = (
                    f'<td class="long-col">'
                    f'<span class="llm-expand">'
                    f'<span class="llm-short">{short_txt} <span class="llm-info">ⓘ</span></span>'
                    f'<span class="llm-full">{full_txt}</span>'
                    f"</span>"
                    f"</td>"
                )
            else:
                cell_html = f"<td>{html.escape(raw_val)}</td>"
            cells.append(cell_html)
        rows_html_parts.append(f"<tr>{''.join(cells)}</tr>")

    table_html = f"""
    <style>
    .llm-table-wrap {{
        max-height: 540px;
        overflow: auto;
        border: 1px solid rgba(156, 163, 175, 0.28);
        border-radius: 10px;
    }}
    .llm-table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 0.83rem;
    }}
    .llm-table thead th {{
        position: sticky;
        top: 0;
        background: {"#152026" if st.session_state.get("ui_theme") == "dark" else "#F9FAFB"};
        color: {"#E2E8F0" if st.session_state.get("ui_theme") == "dark" else "#4B5563"};
        font-weight: 600;
        text-align: left;
        padding: 9px 11px;
        border-bottom: 1px solid rgba(156, 163, 175, 0.35);
        white-space: nowrap;
        z-index: 2;
    }}
    .llm-table tbody td {{
        padding: 8px 11px;
        border-bottom: 1px solid rgba(156, 163, 175, 0.18);
        vertical-align: top;
        white-space: nowrap;
        background: {"#0F181C" if st.session_state.get("ui_theme") == "dark" else "transparent"};
        color: {"#E2E8F0" if st.session_state.get("ui_theme") == "dark" else "inherit"};
    }}
    .llm-table tbody tr:hover {{
        background: rgba(156, 163, 175, 0.06);
    }}
    .llm-table tbody td.long-col {{
        white-space: normal;
        min-width: 220px;
        max-width: 340px;
    }}
    .llm-expand {{
        display: inline-block;
        cursor: default;
        line-height: 1.38;
    }}
    .llm-expand .llm-info {{
        color: #B45309;
        font-weight: 600;
        margin-left: 2px;
    }}
    .llm-expand .llm-full {{
        display: none;
        padding: 0.35rem 0.5rem;
        border-radius: 8px;
        background: rgba(180, 83, 9, 0.08);
        color: inherit;
    }}
    .llm-expand:hover .llm-short {{
        display: none;
    }}
    .llm-expand:hover .llm-full {{
        display: block;
    }}
    </style>
    <div class="llm-table-wrap">
        <table class="llm-table">
            <thead><tr>{headers_html}</tr></thead>
            <tbody>{"".join(rows_html_parts)}</tbody>
        </table>
    </div>
    """
    st.markdown(table_html, unsafe_allow_html=True)


def _render_llmops_tab(agent_decisions: list[dict[str, Any]]) -> None:
    """Sub-vista 2: Auditoría de decisiones del Agente τ (agent_decisions.jsonl)."""
    if not agent_decisions:
        st.info(
            "No hay registros en `logs/agent_decisions.jsonl`. "
            "Se generarán automáticamente al ejecutar despachos con el agente LLM activo."
        )
        return

    rows: list[dict[str, Any]] = []
    for rec in agent_decisions:
        dec = rec.get("decision", {}) if isinstance(rec.get("decision"), dict) else {}
        fuente_raw = str(rec.get("fuente_decision", "LLM_AGENT")).upper()
        is_fallback = "FALLBACK" in fuente_raw
        lat = rec.get("latencia_seg") or rec.get("latency_sec")
        factores = dec.get("factores_clave", [])
        factores_txt = " · ".join(str(f) for f in factores) if isinstance(factores, list) else str(factores)

        rows.append(
            {
                "Registrado": _fmt_ts(rec.get("logged_at_utc") or rec.get("timestamp_ejecucion")),
                "Corte objetivo": _fmt_ts(rec.get("timestamp_objetivo")),
                "Fuente": "Respaldo determinista" if is_fallback else "Agente τ (LLM)",
                "Es Fallback": is_fallback,
                "τ_mode": round(float(dec.get("tau_mode", 0.5)), 2),
                "Régimen": str(dec.get("regimen", "HIBRIDO")).upper(),
                "Horizonte": str(dec.get("horizonte_prioritario", "+1h/+2h")),
                "Latencia (s)": round(float(lat), 2) if isinstance(lat, (int, float)) else None,
                "Iteraciones": int(rec.get("iteraciones_tools", 0)),
                "Factores clave": factores_txt or "—",
                "Contexto": str(rec.get("contexto_extra") or "—"),
                "Justificación": str(dec.get("justificacion") or "—"),
            }
        )

    df_llm = pd.DataFrame(rows)
    n_dec = len(df_llm)
    mean_tau = float(df_llm["τ_mode"].mean())
    valid_lat = df_llm["Latencia (s)"].dropna()
    mean_lat = float(valid_lat.mean()) if not valid_lat.empty else 0.0
    fallback_rate = float(df_llm["Es Fallback"].mean() * 100.0)

    last_cut_short = str(df_llm["Corte objetivo"].iloc[-1])
    if len(last_cut_short) >= 16:
        # "08-12-2026 19:39" -> "08-12 · 19:39"
        last_cut_short = f"{last_cut_short[:5]} · {last_cut_short[11:16]}"

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        _render_kpi_card(
            "Decisiones auditadas",
            f"{n_dec}",
            f"Último: {last_cut_short}",
        )
    with c2:
        _render_kpi_card(
            "τ_mode promedio",
            f"{mean_tau:.2f}",
            f"{int(round(mean_tau * 100))}% Pred. · {100 - int(round(mean_tau * 100))}% Reac.",
            pill_bg="rgba(217, 119, 6, 0.12)",
            pill_fg="#B45309",
        )
    with c3:
        _render_kpi_card(
            "Latencia media LLM",
            f"{mean_lat:.2f} s" if not valid_lat.empty else "—",
            f"Tools: {df_llm['Iteraciones'].mean():.1f} / ciclo",
            pill_bg="rgba(37, 99, 235, 0.12)",
            pill_fg="#1D4ED8",
        )
    with c4:
        fb_bg = "rgba(13, 148, 136, 0.12)" if fallback_rate == 0 else "rgba(220, 38, 38, 0.12)"
        fb_fg = "#0F766E" if fallback_rate == 0 else "#B91C1C"
        _render_kpi_card(
            "Tasa de fallback",
            f"{fallback_rate:.1f}%",
            "0 fallos de API" if fallback_rate == 0 else "Red segura activa",
            pill_bg=fb_bg,
            pill_fg=fb_fg,
        )

    st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)

    df_plot = df_llm.copy()
    df_plot["Ciclo"] = [f"#{i + 1}" for i in range(len(df_plot))]
    custom_hover = list(
        zip(df_plot["Ciclo"], df_plot["Corte objetivo"], df_plot["Régimen"])
    )

    g1, g2 = st.columns([1.45, 1.0])
    with g1:
        st.markdown("#### Trayectoria dinámica de τ_mode")
        fig_tau = go.Figure()
        fig_tau.add_hrect(y0=0.0, y1=0.35, fillcolor="rgba(220,38,38,0.06)", line_width=0)
        fig_tau.add_hrect(y0=0.35, y1=0.70, fillcolor="rgba(217,119,6,0.06)", line_width=0)
        fig_tau.add_hrect(y0=0.70, y1=1.0, fillcolor="rgba(13,148,136,0.06)", line_width=0)
        fig_tau.add_hline(y=0.35, line_dash="dot", line_width=1, line_color="rgba(107,114,128,0.35)")
        fig_tau.add_hline(y=0.70, line_dash="dot", line_width=1, line_color="rgba(107,114,128,0.35)")

        for y_pos, zone_txt, zone_col in (
            (0.175, "Reactivo", "rgba(185, 28, 28, 0.55)"),
            (0.525, "Híbrido", "rgba(180, 83, 9, 0.55)"),
            (0.85, "Predictivo", "rgba(13, 148, 136, 0.55)"),
        ):
            fig_tau.add_annotation(
                xref="paper",
                x=0.99,
                y=y_pos,
                text=zone_txt,
                showarrow=False,
                xanchor="right",
                font=dict(size=11, color=zone_col),
            )

        fig_tau.add_trace(
            go.Scatter(
                x=df_plot["Ciclo"],
                y=df_plot["τ_mode"],
                mode="lines+markers",
                line=dict(color="#2563EB", width=2.4),
                marker=dict(
                    size=9,
                    line=dict(width=1.2, color="#FFFFFF"),
                    color=[REGIME_COLORS.get(r, "#2563EB") for r in df_plot["Régimen"]],
                ),
                customdata=custom_hover,
                hovertemplate=(
                    "<b>Decisión %{customdata[0]}</b> · %{customdata[1]}<br>"
                    "τ_mode: <b>%{y:.2f}</b> (%{customdata[2]})<extra></extra>"
                ),
                name="τ_mode",
            )
        )
        fig_tau.update_layout(
            height=350,
            margin=dict(l=56, r=16, t=16, b=55),
            xaxis=dict(
                title="Secuencia de decisiones",
                title_standoff=10,
                automargin=False,
                showgrid=False,
                tickangle=0,
                nticks=10,
                zeroline=False,
            ),
            yaxis=dict(
                title="τ_mode",
                title_standoff=10,
                automargin=True,
                range=[-0.04, 1.04],
                tickvals=[0.0, 0.35, 0.70, 1.0],
                ticktext=["0.00", "0.35", "0.70", "1.00"],
                gridcolor="rgba(156, 163, 175, 0.16)",
                zeroline=False,
            ),
            font=dict(color="#E2E8F0" if st.session_state.get("ui_theme") == "dark" else "#1F2937"),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_tau, use_container_width=True, theme=None)

    with g2:
        st.markdown("#### Reparto de regímenes activados")
        reg_counts = df_llm["Régimen"].value_counts().reset_index()
        reg_counts.columns = ["Régimen", "Casos"]
        total_cases = int(reg_counts["Casos"].sum())
        reg_counts["Leyenda"] = [
            f"{row['Régimen']} · {row['Casos']} ({(row['Casos'] / total_cases) * 100:.1f}%)"
            for _, row in reg_counts.iterrows()
        ]
        legend_color_map = {
            row["Leyenda"]: REGIME_COLORS.get(row["Régimen"], "#2563EB")
            for _, row in reg_counts.iterrows()
        }

        fig_pie = px.pie(
            reg_counts,
            names="Leyenda",
            values="Casos",
            hole=0.58,
            color="Leyenda",
            color_discrete_map=legend_color_map,
        )
        fig_pie.update_traces(
            textinfo="none",
            sort=False,
            hovertemplate="<b>%{label}</b><extra></extra>",
            marker=dict(line=dict(color="#FFFFFF", width=2)),
        )
        fig_pie.update_layout(
            height=350,
            margin=dict(l=10, r=10, t=16, b=85),
            showlegend=True,
            legend=dict(
                orientation="h",
                yanchor="top",
                y=-0.08,
                xanchor="center",
                x=0.5,
                font=dict(size=12.5),
            ),
            annotations=[
                dict(
                    text=f"<b>{total_cases}</b><br><span style='font-size:11px;color:{'#94A3B8' if st.session_state.get('ui_theme') == 'dark' else '#6B7280'}'>ciclos</span>",
                    x=0.5,
                    y=0.5,
                    font=dict(size=20, color="#E2E8F0" if st.session_state.get("ui_theme") == "dark" else "#1F2937"),
                    showarrow=False,
                )
            ],
            font=dict(color="#E2E8F0" if st.session_state.get("ui_theme") == "dark" else "#1F2937"),
            paper_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_pie, use_container_width=True, theme=None)

    st.markdown(
        '<hr style="margin: 1.1rem 0 0.75rem 0; border: none; '
        'border-top: 1px solid rgba(156, 163, 175, 0.32);" />',
        unsafe_allow_html=True,
    )

    df_llm_show = df_llm.drop(columns=["Es Fallback"]).iloc[::-1].reset_index(drop=True)
    head_col, exp_col, dl_col = st.columns([3.1, 1.15, 1.35], vertical_alignment="bottom")
    head_col.markdown("#### Traza auditable de decisiones del Agente τ")
    if exp_col.button(
        "⛶ Ampliar tabla",
        key="btn_audit_expand_llmops",
        use_container_width=True,
    ):
        _show_expanded_llmops_dialog(df_llm_show)
    dl_col.download_button(
        label="📥 Exportar LLMOps (.csv)",
        data=df_llm_show.to_csv(index=False).encode("utf-8"),
        file_name="auditoria_agente_llmops.csv",
        mime="text/csv",
        use_container_width=True,
    )
    df_llm_preview = df_llm_show.copy()
    for col_name, max_chars in (
        ("Factores clave", 52),
        ("Contexto", 40),
        ("Justificación", 56),
    ):
        if col_name in df_llm_preview.columns:
            df_llm_preview[col_name] = df_llm_preview[col_name].apply(
                lambda v, m=max_chars: _truncate_text(v, m)
            )
    st.dataframe(df_llm_preview, use_container_width=True, hide_index=True)


@st.dialog("Historial de reentrenamientos y promociones", width="large")
def _show_expanded_training_history_dialog(df_full: pd.DataFrame) -> None:
    """Muestra el historial completo con los hashes SHA-256 íntegros."""
    st.caption("Vista ampliada con huella SHA-256 completa de `df_gold.parquet` por cada entrenamiento.")
    st.dataframe(
        df_full,
        use_container_width=True,
        hide_index=True,
        height=min(560, 42 + 35 * len(df_full)),
    )


def _render_mlops_tab(
    model_meta: Optional[dict[str, Any]],
    training_history: list[dict[str, Any]],
) -> None:
    """Sub-vista 3: Modelo LightGBM activo, umbrales calibrados e historial Champion vs. Challenger."""
    if not model_meta:
        st.warning("No se encontró `models/lgbm_v1/metadata.json`.")
        return

    run_id = str(model_meta.get("run_id", "—"))
    trained_at = _fmt_ts(model_meta.get("trained_at_utc"))
    ds = model_meta.get("dataset_summary", {}) if isinstance(model_meta.get("dataset_summary"), dict) else {}
    total_rows = int(ds.get("total_rows_gold", 0))
    n_stations = int(ds.get("n_stations", 0))
    embargo_min = int(ds.get("embargo_minutes", 190))

    hashes = model_meta.get("data_sha256", {}) if isinstance(model_meta.get("data_sha256"), dict) else {}
    gold_sha = str(hashes.get("df_gold.parquet", "—"))
    gold_sha_short = f"{gold_sha[:12]}…" if len(gold_sha) > 12 else gold_sha

    metrics_dict = model_meta.get("metrics", {}) if isinstance(model_meta.get("metrics"), dict) else {}
    mae_1h = float(metrics_dict.get("1h", {}).get("test", {}).get("mae", 0.0))
    mae_2h = float(metrics_dict.get("2h", {}).get("test", {}).get("mae", 0.0))
    mae_3h = float(metrics_dict.get("3h", {}).get("test", {}).get("mae", 0.0))
    wmae = 0.50 * mae_1h + 0.35 * mae_2h + 0.15 * mae_3h

    trained_date = trained_at[:10] if len(trained_at) >= 10 else trained_at
    trained_time = trained_at[11:16] if len(trained_at) >= 16 else ""
    rows_label = (
        f"{total_rows / 1_000_000:.2f} M".replace(".", ",")
        if total_rows >= 1_000_000
        else f"{total_rows:,}".replace(",", ".")
    )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        _render_kpi_card(
            "WMAE en Test ciego",
            f"{wmae:.4f}",
            "Error ponderado (+1h/+2h/+3h)",
            pill_bg="rgba(37, 99, 235, 0.12)",
            pill_fg="#1D4ED8",
        )
    with c2:
        _render_kpi_card(
            "MAE +1h (Test)",
            f"{mae_1h:.4f}",
            f"+2h: {mae_2h:.4f} · +3h: {mae_3h:.4f}",
        )
    with c3:
        _render_kpi_card(
            "Dataset Gold",
            rows_label,
            f"{n_stations} est. · Embargo {embargo_min} min",
        )
    with c4:
        _render_kpi_card(
            "Último entrenamiento",
            trained_date,
            f"{trained_time} UTC · Champion" if trained_time else "Modelo Champion",
            pill_bg="rgba(217, 119, 6, 0.12)",
            pill_fg="#B45309",
            value_size="1.55rem",
        )

    total_rows_fmt = f"{total_rows:,}".replace(",", ".")
    sha_html = (
        f"""
        <span class="sha-expand" title="Pasa el ratón para ver la huella SHA-256 completa">
            <code class="sha-short">{gold_sha_short} <span style="font-family: sans-serif; opacity: 0.75;">ⓘ</span></code>
            <code class="sha-full">{gold_sha}</code>
        </span>
        """
        if len(gold_sha) > 12
        else f"<code>{gold_sha}</code>"
    )

    st.markdown(
        f"""
        <style>
        .sha-expand {{
            display: inline-block;
            cursor: default;
            vertical-align: middle;
        }}
        .sha-expand .sha-full {{
            display: none;
            word-break: break-all;
        }}
        .sha-expand:hover .sha-short {{
            display: none;
        }}
        .sha-expand:hover .sha-full {{
            display: inline;
        }}
        </style>
        <div style="
            margin: 0.7rem 0 0.85rem 0;
            padding: 0.6rem 0.9rem;
            border: 1px solid rgba(156, 163, 175, 0.30);
            border-radius: 10px;
            background: rgba(156, 163, 175, 0.05);
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem 1.4rem;
            align-items: center;
            font-size: 0.84rem;
        ">
            <span><b>🆔 Run ID activo:</b> <code>{run_id}</code></span>
            <span><b>🔐 SHA-256 Gold:</b> {sha_html}</span>
            <span style="opacity: 0.80;"><b>📊 Filas exactas:</b> {total_rows_fmt}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Tabla de métricas por horizonte y umbrales calibrados anti-leakage
    st.markdown("#### Rendimiento en Test y umbrales de saturación calibrados (Validación)")
    thresholds = (
        model_meta.get("occupancy_thresholds", {}).get("saturation_alert_by_horizon", {})
        if isinstance(model_meta.get("occupancy_thresholds"), dict)
        else {}
    )
    horizon_rows: list[dict[str, Any]] = []
    for h_key in ("1h", "2h", "3h"):
        h_info = metrics_dict.get(h_key, {})
        test_m = h_info.get("test", {})
        naive_m = h_info.get("naive_baseline_test", {})
        th_val = thresholds.get(h_key)
        horizon_rows.append(
            {
                "Horizonte": f"+{h_key}",
                "Artefacto": model_meta.get("artifacts", {}).get(h_key, f"lgbm_{h_key}.joblib"),
                "Best iter.": int(h_info.get("best_iteration", 0)),
                "Test MAE": round(float(test_m.get("mae", 0.0)), 4),
                "Naive MAE": round(float(naive_m.get("mae", 0.0)), 4),
                "Test RMSE": round(float(test_m.get("rmse", 0.0)), 4),
                "Test R²": round(float(test_m.get("r2", 0.0)), 4),
                "Umbral Sat. Calib.": f"{float(th_val) * 100:.0f}%" if isinstance(th_val, (int, float)) else "—",
                "F1 Sat. (Calib.)": round(float(test_m.get("f1_full", 0.0)), 4),
                "F1 Vacía (<20%)": round(float(test_m.get("f1_empty", 0.0)), 4),
            }
        )
    st.dataframe(pd.DataFrame(horizon_rows), use_container_width=True, hide_index=True)

    # Historial de reentrenamientos Champion vs. Challenger (training_history.jsonl)
    if training_history:
        hist_rows: list[dict[str, Any]] = []
        hist_rows_full: list[dict[str, Any]] = []
        for entry in reversed(training_history):
            ds_e = entry.get("dataset_summary", {}) if isinstance(entry.get("dataset_summary"), dict) else {}
            m_e = entry.get("metrics", {}) if isinstance(entry.get("metrics"), dict) else {}
            promo = entry.get("promotion", {}) if isinstance(entry.get("promotion"), dict) else {}
            sha_e = str(entry.get("data_sha256", {}).get("df_gold.parquet", "—"))

            m1 = float(m_e.get("1h", {}).get("test_mae", m_e.get("1h", {}).get("test", {}).get("mae", 0.0)))
            m2 = float(m_e.get("2h", {}).get("test_mae", m_e.get("2h", {}).get("test", {}).get("mae", 0.0)))
            m3 = float(m_e.get("3h", {}).get("test_mae", m_e.get("3h", {}).get("test", {}).get("mae", 0.0)))

            verdict = str(promo.get("status") or entry.get("alias") or "RECORDED").upper()
            delta_wmae = promo.get("wmae_improvement")

            base_row = {
                "Run ID": str(entry.get("run_id", "—")),
                "Fecha (UTC)": _fmt_ts(entry.get("trained_at_utc")),
                "Veredicto": verdict,
                "Filas Gold": int(ds_e.get("total_rows_gold", 0)),
                "MAE +1h": round(m1, 4),
                "MAE +2h": round(m2, 4),
                "MAE +3h": round(m3, 4),
                "Δ WMAE": f"{float(delta_wmae):+.5f}" if isinstance(delta_wmae, (int, float)) else "—",
            }
            hist_rows.append(
                {
                    **base_row,
                    "SHA-256 Gold": f"{sha_e[:12]}…" if len(sha_e) > 12 else sha_e,
                }
            )
            hist_rows_full.append(
                {
                    **base_row,
                    "SHA-256 Gold": sha_e,
                }
            )

        st.markdown(
            '<hr style="margin: 1.1rem 0 0.75rem 0; border: none; '
            'border-top: 1px solid rgba(156, 163, 175, 0.32);" />',
            unsafe_allow_html=True,
        )
        head_col, exp_col = st.columns([4.2, 1.3], vertical_alignment="bottom")
        head_col.markdown("#### Historial de reentrenamientos y promociones (`training_history.jsonl`)")
        if exp_col.button(
            "⛶ Ampliar tabla",
            key="btn_audit_expand_training_hist",
            use_container_width=True,
        ):
            _show_expanded_training_history_dialog(pd.DataFrame(hist_rows_full))

        st.dataframe(pd.DataFrame(hist_rows), use_container_width=True, hide_index=True)

    with st.expander("Inspeccionar artefacto técnico completo (`metadata.json`)", expanded=False):
        st.code(json.dumps(model_meta, indent=2, ensure_ascii=False), language="json")


def render_audit_view(
    fleet_history: list[dict[str, Any]],
    agent_decisions: list[dict[str, Any]],
    model_meta: Optional[dict[str, Any]],
    training_history: Optional[list[dict[str, Any]]] = None,
) -> None:
    """Renderiza el panel de auditoría unificado en 3 sub-vistas."""
    st.subheader("Auditoría operativa y MLOps")

    section = st.segmented_control(
        "Dimensión de auditoría",
        options=[
            "📈 Histórico operativo",
            "🤖 Auditoría LLMOps",
            "🧠 Modelo y MLOps",
        ],
        default="📈 Histórico operativo",
        label_visibility="collapsed",
        key="audit_subview_selector",
    )

    if section == "🤖 Auditoría LLMOps":
        _render_llmops_tab(agent_decisions)
    elif section == "🧠 Modelo y MLOps":
        _render_mlops_tab(model_meta, training_history or [])
    else:
        _render_fleet_history_tab(fleet_history)