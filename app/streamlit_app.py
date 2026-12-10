"""Panel operativo interactivo en Streamlit para SmartRebalance ZGZ."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from app.backend import (
    clear_routes_cache,
    configure_runtime_secrets,
    execute_dispatch_from_ui,
    get_output_dir,
    is_demo_mode_enabled,
    load_latest_plan_artifacts,
    verify_session_token,
)
from app.admin_portal import render_admin_portal
from app.demo_portal import render_demo_portal
from app.login_view import render_login_view
from app.sidebar import render_operator_sidebar, render_persistent_tabs
from app.views.dispatch_view import render_dispatch_view
from app.views.shifts_view import render_shifts_view

st.set_page_config(
    page_title="SmartRebalance ZGZ · Panel Operativo",
    page_icon="🚲",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _apply_theme_and_layout_css(theme: str) -> None:
    """Oculta la barra superior de Streamlit dejando visible el botón de abrir barra lateral."""
    is_dark = theme == "dark"

    bg_main = "#0B1114" if is_dark else "#FFFFFF"
    bg_sidebar = "#111B20" if is_dark else "#EEF6F5"
    sidebar_border = "#1E3238" if is_dark else "#D3E6E3"
    bg_input = "#152026" if is_dark else "#FFFFFF"
    text_color = "#F1F5F9" if is_dark else "#1F2937"
    muted_text = "#94A3B8" if is_dark else "#4B5563"
    border_color = "#243840" if is_dark else "#D1D5DB"

    # Estilo minimalista neutro para los botones de tema
    theme_btn_active_bg = "#1E2E36" if is_dark else "#FFFFFF"
    theme_btn_active_border = "#2DD4BF" if is_dark else "#9CA3AF"

    dark_extra_css = (
        """
            /* Tarjetas KPI y expanders en modo oscuro */
            .kpi-card {
                background: #111B20 !important;
                border-color: #1E3238 !important;
            }
            .kpi-card-pill {
                filter: brightness(1.45) saturate(1.15);
            }
            [data-testid="stExpander"],
            [data-testid="stExpander"] details,
            [data-testid="stExpander"] summary,
            [data-testid="stExpander"] summary:hover,
            [data-testid="stExpander"] [data-testid="stExpanderDetails"] {
                background-color: #111B20 !important;
                border-color: #1E3238 !important;
                color: #F1F5F9 !important;
            }
            [data-testid="stExpander"] summary p,
            [data-testid="stExpander"] summary span,
            [data-testid="stExpander"] summary svg {
                color: #F1F5F9 !important;
                fill: #F1F5F9 !important;
            }

            /* Bloques de código st.code (metadata.json) */
            [data-testid="stCode"],
            [data-testid="stCode"] > div,
            [data-testid="stCode"] pre {
                background-color: #0F181C !important;
                border-color: #1E3238 !important;
            }

            /* Controles segmentados (pestañas principales, sub-vistas y selector de rol) */
            [data-testid="stButtonGroup"] button {
                background-color: #152026 !important;
                color: #94A3B8 !important;
                border: 1px solid #243840 !important;
            }
            [data-testid="stButtonGroup"] button p,
            [data-testid="stButtonGroup"] button span {
                color: #94A3B8 !important;
            }
            [data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"],
            [data-testid="stButtonGroup"] button[kind="segmented_controlActive"],
            [data-testid="stButtonGroup"] button[aria-pressed="true"],
            [data-testid="stButtonGroup"] button[aria-checked="true"] {
                background-color: rgba(45, 212, 191, 0.20) !important;
                border: 1.5px solid #2DD4BF !important;
                color: #2DD4BF !important;
                font-weight: 600 !important;
            }
            [data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"] p,
            [data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"] span,
            [data-testid="stButtonGroup"] button[kind="segmented_controlActive"] p,
            [data-testid="stButtonGroup"] button[kind="segmented_controlActive"] span,
            [data-testid="stButtonGroup"] button[aria-pressed="true"] p,
            [data-testid="stButtonGroup"] button[aria-pressed="true"] span,
            [data-testid="stButtonGroup"] button[aria-checked="true"] p,
            [data-testid="stButtonGroup"] button[aria-checked="true"] span {
                color: #2DD4BF !important;
            }

            /* Cajas st.info / st.success / st.warning en oscuro */
            [data-testid="stAlert"],
            [data-testid="stAlertContainer"],
            [data-testid="stAlert"] > div {
                background-color: #13232A !important;
                border: 1px solid #1E3A44 !important;
                color: #E2E8F0 !important;
            }
            [data-testid="stAlert"] p,
            [data-testid="stAlert"] span {
                color: #E2E8F0 !important;
            }

            /* Etiquetas <code> inline (Run ID, SHA-256, U01-U06, etc.) */
            .stApp code {
                background-color: #16252C !important;
                color: #2DD4BF !important;
                border: 1px solid #243840 !important;
            }

            /* Placeholders y botones internos (ojo de contraseña / flecha) en oscuro */
            input::placeholder,
            textarea::placeholder {
                color: #94A3B8 !important;
                opacity: 1 !important;
                -webkit-text-fill-color: #94A3B8 !important;
            }
            [data-testid="stTextInputRootElement"],
            [data-testid="stTextInputRootElement"] div,
            [data-baseweb="base-input"],
            [data-baseweb="base-input"] div,
            [data-baseweb="input"],
            [data-baseweb="input"] div,
            [data-testid="stTextInput"] button {
                background-color: #152026 !important;
                color: #F1F5F9 !important;
                border-color: #243840 !important;
            }
            [data-testid="stTextInput"] button:hover,
            [data-testid="stTextInput"] button:hover div {
                background-color: #1E3238 !important;
            }
            [data-testid="stTextInput"] button svg,
            [data-testid="stTextInput"] button svg * {
                fill: #94A3B8 !important;
                stroke: #94A3B8 !important;
                color: #94A3B8 !important;
            }

            /* Desplegables (selectbox): caja, texto sugerido, flecha derecha y lista popup */
            [data-baseweb="select"] div,
            [data-baseweb="select"] [aria-hidden="true"] {
                background-color: #152026 !important;
                border-color: #243840 !important;
            }
            [data-baseweb="select"] [aria-hidden="true"] {
                color: #94A3B8 !important;
            }
            [data-baseweb="select"] input {
                color: #F1F5F9 !important;
                -webkit-text-fill-color: #F1F5F9 !important;
            }
            [data-baseweb="select"] svg {
                color: #94A3B8 !important;
                fill: #94A3B8 !important;
            }
            [data-baseweb="popover"],
            [data-baseweb="popover"] > div,
            [data-baseweb="popover"] [data-testid="stSelectboxVirtualDropdown"],
            [data-baseweb="popover"] ul,
            ul[role="listbox"],
            [data-baseweb="menu"] {
                background-color: #152026 !important;
                color: #F1F5F9 !important;
                border-color: #243840 !important;
            }
            [data-baseweb="popover"] li,
            [data-baseweb="popover"] li > div,
            ul[role="listbox"] li,
            li[role="option"],
            [data-baseweb="menu"] li {
                background-color: #152026 !important;
                color: #E2E8F0 !important;
            }
            [data-baseweb="popover"] li:hover,
            [data-baseweb="popover"] li:hover > div,
            ul[role="listbox"] li:hover,
            li[role="option"]:hover,
            li[role="option"][aria-selected="true"],
            li[role="option"][aria-selected="true"] > div,
            [data-baseweb="menu"] li:hover {
                background-color: #1E3238 !important;
                color: #2DD4BF !important;
            }

            /* Diálogos modales (st.dialog) sin marco blanco */
            [data-testid="stDialog"] [role="dialog"],
            [data-testid="stModal"] [role="dialog"],
            div[role="dialog"],
            div[role="dialog"] > div,
            div[role="dialog"] > div > div {
                background-color: #0F181C !important;
                color: #F1F5F9 !important;
                border-color: #243840 !important;
            }
            div[role="dialog"] h1,
            div[role="dialog"] h2,
            div[role="dialog"] h3,
            div[role="dialog"] p,
            div[role="dialog"] span {
                color: #F1F5F9 !important;
            }
            div[role="dialog"] button[aria-label="Close"] {
                background-color: transparent !important;
            }
            div[role="dialog"] button[aria-label="Close"] svg {
                fill: #94A3B8 !important;
                color: #94A3B8 !important;
            }

            /* Adaptación suave de tablas nativas st.dataframe (canvas light -> dark) */
            [data-testid="stDataFrame"] {
                filter: invert(0.91) hue-rotate(180deg);
                border-radius: 8px;
                overflow: hidden;
            }
        """
        if is_dark
        else ""
    )

    st.markdown(
        f"""
        <style>
            /* Evitar salto horizontal al aparecer/desaparecer el scroll vertical */
            html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
                scrollbar-gutter: stable;
            }}

            /* Barra superior transparente, manteniendo visible y clickable el botón de abrir sidebar */
            header[data-testid="stHeader"] {{
                background: transparent !important;
                pointer-events: none;
            }}
            [data-testid="stDecoration"],
            [data-testid="stStatusWidget"],
            [data-testid="stToolbarActions"],
            [data-testid="stMainMenu"],
            .stDeployButton {{
                display: none !important;
            }}
            [data-testid="stExpandSidebarButton"],
            header[data-testid="stHeader"] button {{
                pointer-events: auto !important;
                visibility: visible !important;
                color: {text_color} !important;
            }}

            /* Márgenes compactos en el área principal */
            .block-container {{
                padding-top: 1.5rem !important;
                padding-bottom: 2.75rem !important;
            }}
            div[data-testid="stMetric"] {{
            padding: 0.25rem 0;
            }}
            .kpi-card {{
                border: 1px solid rgba(156, 163, 175, 0.24);
                border-radius: 12px;
                padding: 0.75rem 0.65rem;
                text-align: center;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                min-height: 112px;
                background: rgba(156, 163, 175, 0.03);
            }}
            .kpi-card-label {{
                font-size: 0.85rem;
                opacity: 0.78;
                margin-bottom: 0.25rem;
                line-height: 1.2;
            }}
            .kpi-card-value {{
                font-size: 2.05rem;
                font-weight: 400;
                line-height: 1.15;
                white-space: nowrap;
            }}
            .kpi-card-pill-wrap {{
                margin-top: 0.42rem;
                display: flex;
                justify-content: center;
            }}
            .kpi-card-pill {{
                display: inline-flex;
                align-items: center;
                gap: 4px;
                font-size: 0.82rem;
                font-weight: 500;
                padding: 0.16rem 0.7rem;
                border-radius: 999px;
                white-space: nowrap;
            }}
            
            /* Separación entre la línea de las pestañas y las 4 tarjetas */
            div[data-testid="stTabs"] [role="tablist"] {{
                margin-bottom: -0.5rem !important;
            }}
            /* Separación entre las 4 tarjetas y el mapa */
            [data-testid="stIFrame"] {{
                margin-top: 1rem !important;
            }}

            /* Compactar cabecera de la barra lateral y subir botones de tema a la altura de << */
            [data-testid="stSidebarHeader"] {{
                padding: 0.45rem 0.75rem 0 0.75rem !important;
                height: 2.3rem !important;
                min-height: 2.3rem !important;
            }}
            [data-testid="stSidebarUserContent"] {{
                padding-top: 0 !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type {{
                margin-top: -2.2rem !important;
                margin-bottom: 0.15rem !important;
                max-width: 72% !important;
                margin-left: 1rem !important;
            }}
            [data-testid="stSidebarUserContent"] h1 {{
                margin-top: 0.15rem !important;
                padding-top: 0 !important;
            }}

            /* Diseño discreto monocromático e iconos más grandes para sol y luna (sidebar + login) */
            .st-key-login_theme_bar {{
                margin-top: -0.75rem !important;
                margin-bottom: 0 !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button,
            .st-key-login_theme_bar button {{
                min-height: 2.15rem !important;
                height: 2.15rem !important;
                width: 2.4rem !important; min-width: 2.4rem !important;
                padding: 0 !important;
                border-radius: 8px !important;
                box-shadow: none !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button p,
            .st-key-login_theme_bar button p {{
                font-size: 1.35rem !important;
                line-height: 1 !important;
                margin: 0 !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="primary"],
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="primary"]:hover,
            .st-key-login_theme_bar button[kind="primary"],
            .st-key-login_theme_bar button[kind="primary"]:hover {{
                background-color: {theme_btn_active_bg} !important;
                border: 1.5px solid {theme_btn_active_border} !important;
                color: {text_color} !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="primary"] p,
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="primary"] span,
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="primary"]:hover p,
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="primary"]:hover span,
            .st-key-login_theme_bar button[kind="primary"] p,
            .st-key-login_theme_bar button[kind="primary"] span,
            .st-key-login_theme_bar button[kind="primary"]:hover p,
            .st-key-login_theme_bar button[kind="primary"]:hover span {{
                color: {text_color} !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="secondary"],
            .st-key-login_theme_bar button[kind="secondary"] {{
                background-color: transparent !important;
                border: 1px solid transparent !important;
                color: {muted_text} !important;
            }}
            [data-testid="stSidebarUserContent"] div[data-testid="stHorizontalBlock"]:first-of-type button[kind="secondary"]:hover,
            .st-key-login_theme_bar button[kind="secondary"]:hover {{
                border-color: {border_color} !important;
                color: {text_color} !important;
            }}

            /* Colores del tema activo (Claro / Oscuro) */
            .stApp,
            [data-testid="stAppViewContainer"] {{
                background-color: {bg_main} !important;
                color: {text_color} !important;
            }}
            [data-testid="stSidebar"],
            [data-testid="stSidebar"] > div:first-child {{
                background-color: {bg_sidebar} !important;
                color: {text_color} !important;
            }}
            [data-testid="stSidebar"] {{
                border-right: 1px solid {sidebar_border} !important;
            }}
            .stApp h1, .stApp h2, .stApp h3, .stApp h4,
            .stApp p, .stApp label, .stApp span,
            [data-testid="stMetricValue"],
            [data-testid="stMetricLabel"] {{
                color: {text_color};
            }}
            .stApp small,
            [data-testid="stCaptionContainer"] p {{
                color: {muted_text} !important;
            }}

            /* Inputs, desplegables y áreas de texto */
            textarea, input, [data-baseweb="select"] > div {{
                background-color: {bg_input} !important;
                color: {text_color} !important;
                border-color: {border_color} !important;
            }}

            /* Botón principal de despacho en teal Bizi y pestañas */
            [data-testid="stSidebar"] > div button[kind="primary"] {{
                background-color: #0F766E !important;
                border-color: #0F766E !important;
                color: #FFFFFF !important;
            }}
            button[kind="primary"],
            button[kind="primary"] p,
            button[kind="primary"] span,
            button[kind="primary"]:hover,
            button[kind="primary"]:hover p,
            button[kind="primary"]:hover span,
            button[kind="primaryFormSubmit"],
            button[kind="primaryFormSubmit"] p,
            button[kind="primaryFormSubmit"] span,
            button[kind="primaryFormSubmit"]:hover,
            button[kind="primaryFormSubmit"]:hover p,
            button[kind="primaryFormSubmit"]:hover span {{
                color: #FFFFFF !important;
            }}
            button[kind="secondary"] {{
                background-color: {bg_input} !important;
                color: {text_color} !important;
                border: 1px solid {border_color} !important;
            }}
            button[data-baseweb="tab"] p {{
                color: {text_color} !important;
            }}
            hr {{
                border-color: {border_color} !important;
            }}

            /* Ocultar barra flotante superior de tablas (descarga, lupa, ampliar) */
            [data-testid="stElementToolbar"] {{
                display: none !important;
            }}

            /* Ocultar icono de ancla/enlace en los encabezados */
            [data-testid="stHeaderActionElements"] {{
                display: none !important;
            }}
            {dark_extra_css}
        </style>
        """,
        unsafe_allow_html=True,
    )

def _init_session_state(output_dir: Path) -> None:
    """Inicializa o recarga el último plan persistido al cambiar de entorno o si no hay plan en memoria."""
    env_key = str(output_dir.resolve())
    if st.session_state.get("active_env_dir") != env_key or st.session_state.get("active_plan") is None:
        plan, map_html, plan_path, html_path = load_latest_plan_artifacts(output_dir)
        st.session_state["active_env_dir"] = env_key
        st.session_state["active_plan"] = plan
        st.session_state["active_map_html"] = map_html
        st.session_state["active_plan_path"] = plan_path
        st.session_state["active_html_path"] = html_path


def main() -> None:
    if "ui_theme" not in st.session_state:
        st.session_state["ui_theme"] = "light"

    _apply_theme_and_layout_css(st.session_state["ui_theme"])
    secrets_status = configure_runtime_secrets()

    # 1. Restaurar sesión desde URL si el usuario pulsó F5
    auth_role = st.session_state.get("auth_role")
    if auth_role not in ("operator", "admin", "demo"):
        token = st.query_params.get("session", "")
        restored_role, restored_user = verify_session_token(token)
        if restored_role and restored_user:
            st.session_state["auth_role"] = restored_role
            st.session_state["auth_user"] = restored_user
            auth_role = restored_role
        else:
            st.query_params.pop("session", None)
            render_login_view()
            return

    # 2. Portal de Modo Demo (aislado en data/demo/)
    if auth_role == "demo":
        if not is_demo_mode_enabled():
            st.session_state.pop("auth_role", None)
            st.session_state.pop("auth_user", None)
            st.query_params.pop("session", None)
            render_login_view()
            return
        render_demo_portal()
        return

    output_dir = get_output_dir("Producción (data/routes)")
    _init_session_state(output_dir)

    # 3. Portal de Administrador (módulo independiente)
    if auth_role == "admin":
        render_admin_portal(output_dir=output_dir, secrets_status=secrets_status)
        return

    controls = render_operator_sidebar(
        output_dir=output_dir,
        secrets_status=secrets_status,
    )

    if controls.get("clear_cache_clicked"):
        removed_count = clear_routes_cache(output_dir)
        for key in ("active_plan", "active_map_html", "active_plan_path", "active_html_path"):
            st.session_state[key] = None
        st.toast(
            f"Caché borrada ({removed_count} archivos). El próximo despacho saldrá desde base (Cogullada).",
            icon="🗑️",
        )
        st.rerun()

    if controls["run_clicked"]:
        with st.status("Calculando rutas óptimas para la flota…", expanded=True) as status:
            try:
                plan, map_html, plan_path, html_path = execute_dispatch_from_ui(
                    output_dir=output_dir,
                    clean_output=controls["clean_output"],
                    reset_depot=controls["reset_depot"],
                    return_to_base=controls["return_to_base"],
                    skip_etl=controls["skip_etl"],
                    skip_predict=controls["skip_predict"],
                    timestamp_iso=controls["timestamp_iso"],
                    tau_mode_override=controls["tau_mode_override"],
                    horizonte_override=controls["horizonte_override"],
                    contexto_extra=controls["contexto_extra"],
                    use_shift_schedule=controls["use_shift_schedule"],
                    enable_cascade=controls["enable_cascade"],
                )
                st.session_state["active_plan"] = plan
                st.session_state["active_map_html"] = map_html
                st.session_state["active_plan_path"] = plan_path
                st.session_state["active_html_path"] = html_path
                status.update(
                    label=f"Despacho listo: {plan.kpis.total_bikes_moved} bicis en {plan.kpis.total_stops} paradas",
                    state="complete",
                    expanded=False,
                )
            except Exception as exc:
                status.update(label="Error durante el cálculo de rutas", state="error", expanded=True)
                st.exception(exc)

    # Cuerpo principal del operario: 2 pestañas limpias
    active_plan = st.session_state.get("active_plan")
    active_map_html = st.session_state.get("active_map_html")
    active_plan_path = st.session_state.get("active_plan_path")
    active_html_path = st.session_state.get("active_html_path")

    active_tab = render_persistent_tabs(
        {
            "map": "🗺️ Mapa y mi ruta",
            "shifts": "📅 Turnos y cuadrante",
        },
        key="op_active_tab",
    )

    if active_tab == "map":
        render_dispatch_view(
            plan=active_plan,
            map_html=active_map_html,
            plan_path=active_plan_path,
            html_path=active_html_path,
            show_tau_details=False,
            show_downloads=False,
            focus_operator_name=st.session_state.get("auth_user"),
        )
    elif active_tab == "shifts":
        render_shifts_view(current_operator=st.session_state.get("auth_user"))


if __name__ == "__main__":
    main()