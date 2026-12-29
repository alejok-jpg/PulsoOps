import io
import pandas as pd
import streamlit as st


def _read_uploaded_file(uploaded_file) -> pd.DataFrame:
    """Lee un archivo Excel o CSV en memoria sin guardarlo en disco."""
    name = uploaded_file.name.lower()
    if name.endswith(".csv"):
        try:
            df = pd.read_csv(uploaded_file)
        except Exception:
            uploaded_file.seek(0)
            df = pd.read_csv(uploaded_file, sep=";")
    else:
        df = pd.read_excel(uploaded_file)

    # Limpieza básica de nombres de columna y trazabilidad de origen
    df.columns = [str(c).strip() for c in df.columns]
    df["_Archivo_Origen"] = uploaded_file.name
    return df


def _to_excel_bytes(
    consolidated: pd.DataFrame,
    duplicates: pd.DataFrame,
    summary: pd.DataFrame,
    client_name: str,
) -> bytes:
    """Genera el Excel maestro en memoria con 3 pestañas."""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        summary.to_excel(writer, sheet_name="Resumen_Auditoria", index=False)
        consolidated.to_excel(writer, sheet_name="Consolidado", index=False)
        if not duplicates.empty:
            duplicates.to_excel(writer, sheet_name="Duplicados", index=False)
    output.seek(0)
    return output.getvalue()


def render_consolidador(client_name: str):
    st.markdown(
        "Subí múltiples archivos **Excel (`.xlsx` / `.xls`) o `.csv`** para unificarlos, "
        "auditar duplicados y descargar un único reporte maestro."
    )

    uploaded_files = st.file_uploader(
        "Seleccioná 2 o más archivos",
        type=["xlsx", "xls", "csv"],
        accept_multiple_files=True,
    )

    if not uploaded_files:
        st.info("Esperando archivos para procesar. Todo se analiza en memoria y nada queda guardado.")
        return

    dfs = []
    errors = []
    for f in uploaded_files:
        try:
            dfs.append(_read_uploaded_file(f))
        except Exception as e:
            errors.append(f"{f.name}: {e}")

    for err in errors:
        st.error(f"No se pudo leer **{err}**")

    if not dfs:
        return

    # Consolidación
    df_all = pd.concat(dfs, ignore_index=True, sort=False)

    # Opciones de auditoría
    cols_sin_origen = [c for c in df_all.columns if c != "_Archivo_Origen"]
    st.subheader("Configuración rápida de auditoría")
    col_a, col_b = st.columns([2, 1])
    with col_a:
        key_cols = st.multiselect(
            "Columnas clave para detectar duplicados (vacío = toda la fila)",
            options=cols_sin_origen,
        )
    with col_b:
        drop_dups = st.checkbox("Eliminar duplicados del consolidado final", value=False)

    subset = key_cols if key_cols else cols_sin_origen
    dup_mask = df_all.duplicated(subset=subset, keep=False)
    df_dups = df_all[dup_mask].copy()

    df_final = df_all.drop_duplicates(subset=subset, keep="first") if drop_dups else df_all.copy()
    null_cells = int(df_all[cols_sin_origen].isna().sum().sum())

    # Métricas principales
    st.divider()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Archivos leídos", len(dfs))
    m2.metric("Filas totales", len(df_all))
    m3.metric("Filas duplicadas", len(df_dups))
    m4.metric("Celdas vacías", null_cells)

    # Tabla resumen por archivo
    summary_rows = []
    for f, df_part in zip(uploaded_files, dfs):
        part_cols = [c for c in df_part.columns if c != "_Archivo_Origen"]
        summary_rows.append(
            {
                "Cliente": client_name,
                "Archivo": f.name,
                "Filas": len(df_part),
                "Columnas": len(part_cols),
                "Celdas_Vacias": int(df_part[part_cols].isna().sum().sum()),
            }
        )
    df_summary = pd.DataFrame(summary_rows)

    tab1, tab2, tab3 = st.tabs(["Vista consolidada", "Duplicados detectados", "Resumen por archivo"])
    with tab1:
        st.dataframe(df_final.head(200), use_container_width=True)
        if len(df_final) > 200:
            st.caption(f"Mostrando las primeras 200 de {len(df_final)} filas.")
    with tab2:
        if df_dups.empty:
            st.success("No se detectaron duplicados con el criterio elegido.")
        else:
            st.dataframe(df_dups, use_container_width=True)
    with tab3:
        st.dataframe(df_summary, use_container_width=True)

    # Descarga del Excel maestro
    st.divider()
    excel_bytes = _to_excel_bytes(df_final, df_dups, df_summary, client_name)
    safe_client = client_name.replace(" ", "_").lower()
    st.download_button(
        label="⬇️ Descargar Excel Consolidado y Auditado",
        data=excel_bytes,
        file_name=f"pulsoops_consolidado_{safe_client}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True,
    )