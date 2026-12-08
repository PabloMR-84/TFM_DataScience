"""Vista 1: Mapa operativo de rutas y resumen rápido del despacho."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Optional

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
            "Pulsa **Generar nuevo despacho** en el panel izquierdo."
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
            <div style="padding: 0.25rem 0;">
                <div style="font-size: 0.875rem; opacity: 0.8; margin-bottom: 0.2rem;">
                    Corte operativo
                </div>
                <div style="font-size: 2.15rem; font-weight: 400; line-height: 1.15;">
                    {hora_corte}
                </div>
                <div style="margin-top: 0.35rem;">
                    <span style="display: inline-block; background-color: rgba(27, 127, 58, 0.12); color: #1B7F3A; font-size: 0.875rem; font-weight: 500; padding: 0.15rem 0.65rem; border-radius: 999px;">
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
            <div style="padding: 0.25rem 0;">
                <div style="font-size: 0.875rem; opacity: 0.8; margin-bottom: 0.2rem;">
                    Bicis a mover
                </div>
                <div style="font-size: 2.15rem; font-weight: 500; line-height: 1.15;">
                    <span style="color: #16A34A;">↑{k.total_pickups}</span>
                    <span style="opacity: 0.45; font-weight: 300;"> / </span>
                    <span style="color: #2563EB;">↓{k.total_dropoffs}</span>
                </div>
                <div style="margin-top: 0.35rem;">
                    <span style="display: inline-block; background-color: rgba(27, 127, 58, 0.12); color: #1B7F3A; font-size: 0.875rem; font-weight: 500; padding: 0.15rem 0.65rem; border-radius: 999px;">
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
            <div style="padding: 0.25rem 0;">
                <div style="font-size: 0.875rem; opacity: 0.8; margin-bottom: 0.2rem;">
                    Paradas totales
                </div>
                <div style="font-size: 2.15rem; font-weight: 400; line-height: 1.15;">
                    {k.total_stops}
                </div>
                <div style="margin-top: 0.35rem;">
                    <span style="display: inline-block; background-color: rgba(27, 127, 58, 0.12); color: #1B7F3A; font-size: 0.875rem; font-weight: 500; padding: 0.15rem 0.65rem; border-radius: 999px;">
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
            <div style="padding: 0.25rem 0;">
                <div style="font-size: 0.875rem; opacity: 0.8; margin-bottom: 0.2rem;">
                    Duración máx.
                </div>
                <div style="font-size: 2.15rem; font-weight: 400; line-height: 1.15;">
                    {k.max_route_duration_min:.0f} min
                </div>
                <div style="margin-top: 0.35rem;">
                    <span style="display: inline-block; background-color: rgba(27, 127, 58, 0.12); color: #1B7F3A; font-size: 0.875rem; font-weight: 500; padding: 0.15rem 0.65rem; border-radius: 999px;">
                        Límite ≤ 90 min
                    </span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

   # Mapa interactivo ocupando el protagonismo inmediato de la pantalla (sin marca Leaflet)
    if map_html:
        clean_map_html = map_html.replace(
            "</head>",
            "<style>.leaflet-control-attribution { display: none !important; }</style></head>",
            1,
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

    # Descargas rápidas (ocultas para el operario; visibles en modo administrador)
    if show_downloads:
        dl1, dl2, _ = st.columns([1, 1, 3])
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

    # Bloque técnico opcional (oculto para el operario; se usará en modo administrador)
    if show_tau_details:
        with st.expander(f"Detalle técnico · τ_mode = {plan.tau_mode:.2f} ({plan.regimen})"):
            if agent_record is not None:
                dec = agent_record.get("decision", {})
                st.write(dec.get("justificacion", ""))
                factores = dec.get("factores_clave", [])
                if factores:
                    st.caption("Factores clave: " + " · ".join(str(f) for f in factores))
            else:
                st.write(
                    f"Plan resuelto con τ = {plan.tau_mode:.2f} "
                    f"en régimen **{plan.regimen}** (horizonte **{plan.horizonte_prioritario}**)."
                )