"""Vista 1: Mapa operativo de rutas y resumen rápido del despacho."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from routing.schemas import RoutePlan


def render_dispatch_view(
    plan: Optional[RoutePlan],
    map_html: Optional[str],
    plan_path: Optional[Path],
    html_path: Optional[Path],
    agent_record: Optional[dict[str, Any]] = None,
    show_tau_details: bool = False,
    show_downloads: bool = False,
    focus_operator_name: Optional[str] = None,
) -> None:
    """Renderiza una barra compacta de KPIs y el mapa Folium sin necesidad de scroll."""
    if plan is None:
        st.info(
            "No hay ningún plan activo cargado. "
            "Pulsa **Generar nuevo despliegue** en el panel izquierdo."
        )
        return

    k = plan.kpis

    # Extraer hora (HH:MM) y fecha (DD-MM-YYYY) del timestamp objetivo
    try:
        dt_obj = datetime.fromisoformat(plan.timestamp_objetivo)
        hora_corte = dt_obj.strftime("%H:%M")
        fecha_corte = dt_obj.strftime("%d-%m-%Y")
    except ValueError:
        hora_corte = plan.timestamp_objetivo[11:16]
        parts = plan.timestamp_objetivo[:10].split("-")
        fecha_corte = f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else plan.timestamp_objetivo[:10]

    # Fila superior compacta: 4 KPIs operativos esenciales
    c1, c2, c3, c4 = st.columns(4)

    with c1:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-card-label">Corte operativo</div>
                <div class="kpi-card-value">{hora_corte}</div>
                <div class="kpi-card-pill-wrap">
                    <span class="kpi-card-pill" style="background-color: rgba(13, 148, 136, 0.12); color: #0F766E;">
                        {fecha_corte}
                    </span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c2:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-card-label">Bicis a mover</div>
                <div class="kpi-card-value" style="font-weight: 500;">
                    <span style="color: #16A34A;">↑{k.total_pickups}</span>
                    <span style="opacity: 0.45; font-weight: 300;"> / </span>
                    <span style="color: #2563EB;">↓{k.total_dropoffs}</span>
                </div>
                <div class="kpi-card-pill-wrap">
                    <span class="kpi-card-pill" style="background-color: rgba(13, 148, 136, 0.12); color: #0F766E;">
                        ↑ {k.active_vehicles} furgonetas activas
                    </span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c3:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-card-label">Paradas totales</div>
                <div class="kpi-card-value">{k.total_stops}</div>
                <div class="kpi-card-pill-wrap">
                    <span class="kpi-card-pill" style="background-color: rgba(13, 148, 136, 0.12); color: #0F766E;">
                        Distancia: {k.total_distance_km:.1f} km
                    </span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c4:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-card-label">Duración máx.</div>
                <div class="kpi-card-value">{k.max_route_duration_min:.0f} min</div>
                <div class="kpi-card-pill-wrap">
                    <span class="kpi-card-pill" style="background-color: rgba(13, 148, 136, 0.12); color: #0F766E;">
                        Límite ≤ 90 min
                    </span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Bloque técnico opcional (oculto para el operario; visible en modo administrador)
    if show_tau_details:
        st.markdown("<div style='height:0.55rem;'></div>", unsafe_allow_html=True)
        with st.expander(
            f"Detalle técnico · $\\tau_{{\\text{{mode}}}}$ = {plan.tau_mode:.2f} ({plan.regimen})",
            expanded=False,
        ):
            # 1. Metadatos de decisión y ejecución del solver
            fuente_raw = (
                str(agent_record.get("fuente_decision", "LLM_AGENT")).upper()
                if agent_record is not None
                else "MANUAL"
            )
            fuente_map = {
                "LLM_AGENT": "Agente τ (LLM)",
                "FALLBACK_DETERMINISTA": "Respaldo determinista",
                "MANUAL": "Manual / Sin traza",
            }
            fuente_lbl = fuente_map.get(fuente_raw, fuente_raw)

            peso_pred = int(round(plan.tau_mode * 100))
            peso_reac = 100 - peso_pred
            origen_lbl = (
                "Base (Cogullada)"
                if getattr(plan, "start_mode", "depot") == "depot"
                else "Encadenado (en calle)"
            )
            retorno_lbl = " · Con retorno" if getattr(plan, "return_to_base", False) else ""

            solver_status_raw = str(getattr(plan, "solver_status", "OK")).upper()
            solver_status_map = {
                "OPTIMAL_OR_FEASIBLE": "Óptimo / Factible",
                "NO_CANDIDATES": "Sin candidatas",
                "NO_SOLUTION": "Sin solución",
            }
            solver_lbl = solver_status_map.get(solver_status_raw, solver_status_raw)
            runtime_sec = getattr(plan, "solver_runtime_sec", None)
            solver_txt = (
                f"{solver_lbl} ({runtime_sec:.1f} s)"
                if isinstance(runtime_sec, (int, float))
                else solver_lbl
            )

            st.markdown(
                """
                <style>
                .st-key-tau_info_pop [data-testid="stPopoverButton"] > :not(:has(p)) {
                    display: none !important;
                }
                .st-key-tau_info_pop [data-testid="stPopoverButton"] [data-testid="stMarkdownContainer"] {
                    margin: 0 !important;
                    padding: 0 !important;
                    width: auto !important;
                    display: flex !important;
                    align-items: center !important;
                    justify-content: center !important;
                }
                .st-key-tau_info_pop [data-testid="stPopoverButton"] {
                    width: 1.75rem !important;
                    min-width: 1.75rem !important;
                    height: 1.75rem !important;
                    min-height: 1.75rem !important;
                    padding: 0 !important;
                    gap: 0 !important;
                    border-radius: 50% !important;
                    border: 1.5px solid rgba(107, 114, 128, 0.55) !important;
                    background: rgba(156, 163, 175, 0.08) !important;
                    display: flex !important;
                    align-items: center !important;
                    justify-content: center !important;
                    margin-left: auto !important;
                }
                .st-key-tau_info_pop [data-testid="stPopoverButton"]:hover {
                    border-color: #0F766E !important;
                    background: rgba(13, 148, 136, 0.10) !important;
                }
                .st-key-tau_info_pop [data-testid="stPopoverButton"] p {
                    font-family: Georgia, serif !important;
                    font-style: italic !important;
                    font-weight: 700 !important;
                    font-size: 0.95rem !important;
                    line-height: 1 !important;
                    margin: 0 !important;
                    padding: 0 !important;
                }
                [data-testid="stPopoverBody"] .katex-display {
                    overflow: hidden !important;
                    font-size: 0.92rem !important;
                    margin: 0.35rem 0 !important;
                }
                </style>
                """,
                unsafe_allow_html=True,
            )

            t1, t2, t3, t4, t_info = st.columns([1.2, 1.3, 1.2, 1.3, 0.35])
            t1.markdown(f"**Fuente decisión**<br>{fuente_lbl}", unsafe_allow_html=True)
            t2.markdown(
                f"**Balance (Reac. / Pred.)**<br>{peso_reac}% / {peso_pred}% · `{plan.horizonte_prioritario}`",
                unsafe_allow_html=True,
            )
            t3.markdown(
                f"**Origen flota**<br>{origen_lbl}{retorno_lbl}",
                unsafe_allow_html=True,
            )
            t4.markdown(f"**Solver OR-Tools**<br>{solver_txt}", unsafe_allow_html=True)
            with t_info:
                with st.container(key="tau_info_pop"):
                    with st.popover("i", help="¿Qué es el parámetro τ?"):
                        st.markdown(r"**¿Qué es $\tau_{\text{mode}}$?**")
                        st.markdown(
                            "Parámetro entre **0** (reactivo) y **1** (predictivo) que combina la ocupación "
                            "**real actual** de cada estación con la **previsión futura de LightGBM**:"
                        )
                        st.latex(
                            r"y_{\text{eff}} = (1 - \tau_{\text{mode}}) \cdot y_{\text{actual}} "
                            r"+ \tau_{\text{mode}} \cdot \hat{y}_{\text{futura}}"
                        )
                        st.caption(
                            f"En este corte, OR-Tools pondera un **{peso_reac}%** el estado real actual y un "
                            f"**{peso_pred}%** la predicción a `{plan.horizonte_prioritario}` "
                            "(respetando siempre las bicis y anclajes libres reales disponibles)."
                        )

            st.markdown(
                '<hr style="margin: 0.55rem 0 0.75rem 0; border: none; '
                'border-top: 1px solid rgba(156, 163, 175, 0.3);" />',
                unsafe_allow_html=True,
            )

            # 2. Explicabilidad del agente (o aviso si no hay registro asociado)
            if agent_record is not None:
                dec = agent_record.get("decision", {})
                justificacion = dec.get("justificacion", "").strip()
                factores = dec.get("factores_clave", [])

                if justificacion:
                    st.markdown(f"**Justificación del agente:** {justificacion}")
                if factores:
                    tags = " · ".join(f"`{f}`" for f in factores)
                    st.markdown(f"**Factores clave:** {tags}")
            else:
                st.caption(
                    f"Plan resuelto con τ = {plan.tau_mode:.2f} en régimen **{plan.regimen}** "
                    f"(horizonte **{plan.horizonte_prioritario}**) sin registro asociado del agente LLM "
                    f"para este corte (modo manual o sin coincidencia en `agent_decisions.jsonl`)."
                )


    # Mapa interactivo ocupando el protagonismo inmediato de la pantalla (sin marca Leaflet)
    if map_html:
        clean_map_html = (
            map_html.replace("🩵", "🟡")
            .replace("\\ud83e\\ude75", "🟡")
            .replace("#17becf", "#eab308")
            .replace(
                "</head>",
                "<style>.leaflet-control-attribution { display: none !important; }</style></head>",
                1,
            )
        )
        focus_js_val = (
            f'"{focus_operator_name.replace(chr(34), "")}"'
            if focus_operator_name
            else "null"
        )
        legend_script = f"""
        <script>
        window.addEventListener("load", function() {{
            setTimeout(function() {{
                // 0. Botón nativo de centrado en la barra de zoom (+ / -)
                var leafletMap = null;
                if (typeof L !== "undefined") {{
                    var keys = Object.keys(window);
                    for (var i = 0; i < keys.length; i++) {{
                        try {{
                            if (window[keys[i]] instanceof L.Map) {{
                                leafletMap = window[keys[i]];
                                break;
                            }}
                        }} catch (err) {{}}
                    }}
                }}

                if (leafletMap) {{
                    var initialCenter = leafletMap.getCenter();
                    var initialZoom = leafletMap.getZoom();
                    var zoomBar = document.querySelector(".leaflet-control-zoom");
                    if (zoomBar && !zoomBar.querySelector(".leaflet-control-zoom-center")) {{
                        var centerBtn = document.createElement("a");
                        centerBtn.className = "leaflet-control-zoom-center";
                        centerBtn.href = "#";
                        centerBtn.title = "Centrar en la zona de rutas";
                        centerBtn.setAttribute("role", "button");
                        centerBtn.setAttribute("aria-label", "Centrar en la zona de rutas");
                        centerBtn.style.cssText = "display:flex; align-items:center; justify-content:center;";
                        centerBtn.innerHTML = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"></circle><line x1="12" y1="2" x2="12" y2="6"></line><line x1="12" y1="18" x2="12" y2="22"></line><line x1="2" y1="12" x2="6" y2="12"></line><line x1="18" y1="12" x2="22" y2="12"></line></svg>';

                        if (L.DomEvent && L.DomEvent.disableClickPropagation) {{
                            L.DomEvent.disableClickPropagation(centerBtn);
                        }}
                        centerBtn.addEventListener("click", function(e) {{
                            e.preventDefault();
                            e.stopPropagation();
                            var bounds = L.latLngBounds([]);
                            leafletMap.eachLayer(function(layer) {{
                                if (layer instanceof L.Polyline && !(layer instanceof L.Polygon)) {{
                                    var b = layer.getBounds();
                                    if (b && b.isValid()) bounds.extend(b);
                                }}
                            }});
                            if (bounds.isValid()) {{
                                leafletMap.fitBounds(bounds, {{ padding: [35, 35], maxZoom: 15, animate: true }});
                            }} else {{
                                leafletMap.setView(initialCenter, initialZoom, {{ animate: true }});
                            }}
                        }});
                        zoomBar.appendChild(centerBtn);
                    }}
                }}

                var overlays = document.querySelector(".leaflet-control-layers-overlays");
                if (!overlays) return;

                var focusName = {focus_js_val};
                var labels = Array.from(overlays.querySelectorAll("label"));

                // 1. Botón "Seleccionar todo / Deseleccionar todo" en la leyenda
                var btn = document.createElement("button");
                btn.type = "button";
                btn.textContent = "Seleccionar todo";
                btn.style.cssText = "width:100%; margin:4px 0 6px 0; padding:4px 8px; font-size:12px; cursor:pointer; border:1px solid #9CA3AF; border-radius:6px; background:#F3F4F6; color:#111827; font-weight:600;";
                btn.addEventListener("click", function(e) {{
                    e.preventDefault();
                    e.stopPropagation();
                    var checkboxes = overlays.querySelectorAll("input[type='checkbox']");
                    var allChecked = Array.from(checkboxes).every(function(cb) {{ return cb.checked; }});
                    checkboxes.forEach(function(cb) {{
                        if (allChecked && cb.checked) cb.click();
                        if (!allChecked && !cb.checked) cb.click();
                    }});
                    btn.textContent = allChecked ? "Seleccionar todo" : "Ocultar todas";
                }});
                overlays.insertBefore(btn, overlays.firstChild);

                // 2. Si es un operario, dejar marcada solo su ruta (o ninguna si no es su turno)
                if (focusName) {{
                    var target = focusName.toLowerCase();
                    labels.forEach(function(lbl) {{
                        var cb = lbl.querySelector("input[type='checkbox']");
                        if (!cb) return;
                        var text = (lbl.textContent || "").toLowerCase();
                        var isMine = text.indexOf(target) !== -1;
                        if (!isMine && cb.checked) {{
                            cb.click();
                        }}
                    }});
                }}
            }}, 150);
        }});
        </script>
        """
        clean_map_html = clean_map_html.replace("</body>", f"{legend_script}</body>", 1)
        components.html(clean_map_html, height=580, scrolling=False)
    else:
        st.warning("No se encontró el archivo HTML del mapa para este plan.")

    # Hoja de ruta paso a paso para el operario conectado (sin descarga CSV)
    if focus_operator_name and plan.routes:
        from app.backend import format_unit_name, get_shift_overview
        from routing.config import VEHICLE_CAPACITY

        shift_info = get_shift_overview(plan)
        van_labels = shift_info.get("van_labels", {})

        assigned_route = None
        for r in plan.routes:
            raw_lbl = van_labels.get(r.vehicle_id, "")
            op_name = raw_lbl.split(" · ", 1)[1].strip() if " · " in raw_lbl else ""
            if op_name.lower() == focus_operator_name.strip().lower():
                assigned_route = r
                break

        st.divider()
        if assigned_route is None:
            st.info(
                f"No tienes ruta activa asignada en este ciclo ({plan.timestamp_objetivo})."
            )
        else:
            unit_name = format_unit_name(assigned_route.vehicle_id)
            st.markdown(f"### 📋 Mi hoja de ruta · {unit_name}")

            route_pickups = sum(
                s.bikes_quantity for s in assigned_route.stops if s.action == "PICKUP"
            )
            route_dropoffs = sum(
                s.bikes_quantity for s in assigned_route.stops if s.action != "PICKUP"
            )

            m1, m2, m3, m4 = st.columns(4)
            with m1:
                st.markdown(
                    f"""
                    <div class="kpi-card">
                        <div class="kpi-card-label">Paradas</div>
                        <div class="kpi-card-value">{len(assigned_route.stops)}</div>
                        <div class="kpi-card-pill-wrap">
                            <span class="kpi-card-pill" style="background-color: rgba(13, 148, 136, 0.12); color: #0F766E;">
                                Distancia: {assigned_route.route_distance_km:.1f} km
                            </span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with m2:
                st.markdown(
                    f"""
                    <div class="kpi-card">
                        <div class="kpi-card-label">Bicis a mover</div>
                        <div class="kpi-card-value" style="font-weight: 500;">
                            <span style="color: #16A34A;">↑{route_pickups}</span>
                            <span style="opacity: 0.45; font-weight: 300;"> / </span>
                            <span style="color: #2563EB;">↓{route_dropoffs}</span>
                        </div>
                        <div class="kpi-card-pill-wrap">
                            <span class="kpi-card-pill" style="background-color: rgba(13, 148, 136, 0.12); color: #0F766E;">
                                {assigned_route.total_bikes_moved} movimientos totales
                            </span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with m3:
                st.markdown(
                    f"""
                    <div class="kpi-card">
                        <div class="kpi-card-label">Carga (ini → fin)</div>
                        <div class="kpi-card-value">{assigned_route.initial_load} → {assigned_route.final_load} / {VEHICLE_CAPACITY}</div>
                        <div class="kpi-card-pill-wrap">
                            <span class="kpi-card-pill" style="background-color: rgba(13, 148, 136, 0.12); color: #0F766E;">
                                Capacidad máx. {VEHICLE_CAPACITY} bicis
                            </span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with m4:
                st.markdown(
                    f"""
                    <div class="kpi-card">
                        <div class="kpi-card-label">Duración ruta</div>
                        <div class="kpi-card-value">{assigned_route.route_duration_min:.1f} min</div>
                        <div class="kpi-card-pill-wrap">
                            <span class="kpi-card-pill" style="background-color: rgba(13, 148, 136, 0.12); color: #0F766E;">
                                Traslado: {assigned_route.approach_time_min:.1f} min
                            </span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)

            if not assigned_route.stops:
                st.info(f"{unit_name} no tiene paradas asignadas en este ciclo.")
            else:
                stops_rows = []
                for s in assigned_route.stops:
                    eta_short = (
                        s.eta[11:16] if s.eta and len(s.eta) >= 16 else (s.eta or "-")
                    )
                    stops_rows.append(
                        {
                            "Parada": s.stop_order,
                            "Estación": f"{s.station_name} (#{s.station_id})",
                            "Acción": "Recogida" if s.action == "PICKUP" else "Entrega",
                            "Bicis": s.bikes_quantity,
                            "Carga tras parada": f"{s.expected_van_load}/{VEHICLE_CAPACITY}",
                            "Conducción (min)": f"{s.travel_time_from_prev_min:.1f}",
                            "Dist. (km)": f"{s.distance_from_prev_km:.2f}",
                            "Acum. (min)": f"{s.cumulative_route_time_min:.1f}",
                            "Hora llegada": eta_short,
                        }
                    )

                if assigned_route.start_location_type == "DEPOT":
                    origin_label = "Base Cogullada"
                elif (
                    assigned_route.start_location_type == "STATION"
                    and assigned_route.start_station_id is not None
                ):
                    origin_label = f"Estación #{assigned_route.start_station_id}"
                else:
                    origin_label = assigned_route.start_location_type

                origin_badge = (
                    '<span style="display:inline-block; padding:2px 10px; border-radius:999px; '
                    'font-size:0.8rem; font-weight:600; background:rgba(156,163,175,0.18); color:#6B7280;">'
                    'Salida</span>'
                )
                origin_row = {
                    "Parada": "0",
                    "Estación": origin_label,
                    "Acción": origin_badge,
                    "Bicis": "—",
                    "Carga tras parada": f"{assigned_route.initial_load}/{VEHICLE_CAPACITY}",
                    "Conducción (min)": "—",
                    "Dist. (km)": "—",
                    "Acum. (min)": "—",
                    "Hora llegada": "—",
                }

                headers_html = "".join(
                    f'<th style="text-align:left; padding:10px 12px; font-size:0.84rem; '
                    f'border-bottom:1px solid rgba(156,163,175,0.35); opacity:0.8;">{col}</th>'
                    for col in stops_rows[0].keys()
                )
                body_rows = [
                    '<tr style="background:rgba(156,163,175,0.05); opacity:0.75;">'
                    + "".join(
                        f'<td style="padding:9px 12px; font-size:0.88rem; '
                        f'border-bottom:1px solid rgba(156,163,175,0.2);">{val}</td>'
                        for val in origin_row.values()
                    )
                    + "</tr>"
                ]
                for row in stops_rows:
                    cells = []
                    for col, val in row.items():
                        if col == "Acción":
                            if val == "Recogida":
                                badge = (
                                    '<span style="display:inline-block; padding:2px 10px; border-radius:999px; '
                                    'font-size:0.8rem; font-weight:600; background:rgba(22,163,74,0.14); color:#16A34A;">'
                                    'Recogida</span>'
                                )
                            else:
                                badge = (
                                    '<span style="display:inline-block; padding:2px 10px; border-radius:999px; '
                                    'font-size:0.8rem; font-weight:600; background:rgba(37,99,235,0.14); color:#2563EB;">'
                                    'Entrega</span>'
                                )
                            cells.append(
                                f'<td style="padding:9px 12px; font-size:0.88rem; '
                                f'border-bottom:1px solid rgba(156,163,175,0.2);">{badge}</td>'
                            )
                        else:
                            cells.append(
                                f'<td style="padding:9px 12px; font-size:0.88rem; '
                                f'border-bottom:1px solid rgba(156,163,175,0.2);">{val}</td>'
                            )
                    body_rows.append("<tr>" + "".join(cells) + "</tr>")

                st.markdown(
                    f"""
                    <div style="overflow-x:auto; border:1px solid rgba(156,163,175,0.3); border-radius:10px; margin-top:0.5rem;">
                        <table style="width:100%; border-collapse:collapse;">
                            <thead><tr>{headers_html}</tr></thead>
                            <tbody>{"".join(body_rows)}</tbody>
                        </table>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    # Descargas rápidas (ocultas para el operario; visibles en modo administrador)
    if show_downloads:
        st.markdown("<div style='height:0.15rem;'></div>", unsafe_allow_html=True)
        dl1, dl2, _ = st.columns([1.6, 1.6, 1.8])
        if html_path and html_path.exists():
            dl1.download_button(
                label="📥 Descargar mapa (.html)",
                data=html_path.read_text(encoding="utf-8"),
                file_name=html_path.name,
                mime="text/html",
                use_container_width=True,
            )
        if plan_path and plan_path.exists():
            dl2.download_button(
                label="📄 Descargar plan (.json)",
                data=plan_path.read_text(encoding="utf-8"),
                file_name=plan_path.name,
                mime="application/json",
                use_container_width=True,
            )