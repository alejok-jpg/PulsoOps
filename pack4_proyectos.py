import streamlit as st
import streamlit.components.v1 as components


def render_proyectos(client_name: str):
    st.markdown(
        "Gestioná tareas, columnas personalizadas, importación/exportación de Excel y "
        "asistencia con IA para auditoría, reportes a clientes y desglose de entregables."
    )

    project_url = st.secrets.get("PROJECT_TRACKER_URL", "")

    if not project_url:
        st.warning(
            "Falta configurar la URL del módulo en **Settings → Secrets** "
            "(`PROJECT_TRACKER_URL`)."
        )
        return

    c1, c2 = st.columns([2, 1])
    with c1:
        st.info(f"Entorno operativo habilitado para **{client_name}** · Herramienta stateless.")
    with c2:
        st.link_button(
            "↗️ Abrir en pantalla completa",
            project_url,
            use_container_width=True,
        )

    st.divider()
    with st.spinner("Cargando Project Tracker (si el servidor estaba en reposo puede demorar unos segundos)..."):
        components.iframe(project_url, height=760, scrolling=True)
