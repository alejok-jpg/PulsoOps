import hashlib
import streamlit as st
from pack1_consolidador import render_consolidador
from pack2_tableros import render_tablero_kpis
from pack3_calendarios import render_calendarios
from pack4_proyectos import render_proyectos

st.set_page_config(
    page_title="PulsoOps | Centro de Automatización",
    page_icon="⚡",
    layout="wide",
)

MODULE_LABELS = {
    "consolidador": "📊 Pack 1: Consolidador & Auditor Excel",
    "tablero_kpis": "📈 Pack 2: Tablero de KPIs",
    "calendarios": "📅 Pack 3: Generador de Calendarios",
    "proyectos" : "📋 Pack 4: Gestión de Proyectos",
}


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def load_users() -> dict:
    """Lee usuarios desde st.secrets (producción) o usa demo local si no existe."""
    try:
        if "users" in st.secrets:
            return dict(st.secrets["users"])
    except Exception:
        pass

    # Respaldo solo para pruebas locales antes de configurar .streamlit/secrets.toml
    return {
        "demo": {
            "password_hash": hash_password("demo123"),
            "client_name": "PulsoOps Demo",
            "allowed_modules": ["consolidador", "tablero_kpis", "calendarios", "proyectos"],
        }
    }


def render_login(users: dict):
    st.markdown("## ⚡ PulsoOps")
    st.caption("Plataforma privada de automatización y control operativo.")
    st.divider()

    col1, col2, col3 = st.columns([1, 1.5, 1])
    with col2:
        with st.form("login_form"):
            username = st.text_input("Usuario").strip().lower()
            password = st.text_input("Contraseña", type="password")
            submitted = st.form_submit_button("Ingresar", use_container_width=True)

            if submitted:
                user_data = users.get(username)
                if user_data and hash_password(password) == user_data["password_hash"]:
                    expires_at = user_data.get("expires_at")
                    if expires_at:
                        try: 
                            if date.today()> date.fromisoformat(expires_at):
                                st.error("Tu acceso de prueba ha vencido. Contactá a PulsoOps para renovarlo.")
                                return
                        except ValueError:
                            st.error("Error en la configuración de vencimiento de la cuenta.")
                            return
                    st.session_state["auth_user"] = {
                        "username": username,
                        "client_name": user_data.get("client_name", username),
                        "allowed_modules": list(user_data.get("allowed_modules", [])),
                    }
                    st.rerun()
                else:
                    st.error("Usuario o contraseña incorrectos.")


def main():
    users = load_users()

    if "auth_user" not in st.session_state:
        render_login(users)
        return

    user = st.session_state["auth_user"]
    allowed = [m for m in user["allowed_modules"] if m in MODULE_LABELS]

    with st.sidebar:
        st.markdown("### ⚡ PulsoOps")
        st.markdown(f"**Cliente:** {user['client_name']}")
        st.divider()

        if not allowed:
            st.warning("Tu usuario no tiene módulos habilitados.")
            if st.button("Cerrar sesión", use_container_width=True):
                del st.session_state["auth_user"]
                st.rerun()
            return

        selected_module = st.radio(
            "Herramientas habilitadas",
            options=allowed,
            format_func=lambda k: MODULE_LABELS[k],
        )

        st.divider()
        if st.button("Cerrar sesión", use_container_width=True):
            del st.session_state["auth_user"]
            st.rerun()

    # Ruteo principal según el módulo elegido
    st.title(MODULE_LABELS[selected_module])
    st.caption(f"Entorno dedicado para **{user['client_name']}** · Procesamiento en memoria (stateless).")
    st.divider()

    if selected_module == "consolidador":
        render_consolidador(user["client_name"])
    elif selected_module == "tablero_kpis":
        render_tablero_kpis(user["client_name"])
    elif selected_module == "calendarios":
        render_calendarios(user["client_name"])
    elif selected_module == "proyectos":
        render_proyectos(user["client_name"])


if __name__ == "__main__":
    main()
