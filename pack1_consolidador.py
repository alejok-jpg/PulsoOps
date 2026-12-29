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


def _normalize_key(series: pd.Series) -> pd.Series:
    """Normaliza la columna clave para que coincidan números/textos sin espacios ni '.0'."""
    return (
        series.astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )


def _to_excel_bytes(
    consolidated: pd.DataFrame,
    duplicates: pd.DataFrame,
    summary: pd.DataFrame,
    client_name: str,
) -> bytes:
    """Genera el Excel maestro en memoria."""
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
        "cruzarlos por columna clave o auditar duplicados en un único reporte maestro."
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
    valid_files = []
    errors = []
    for f in uploaded_files:
        try:
            dfs.append(_read_uploaded_file(f))
            valid_files.append(f)
        except Exception as e:
            errors.append(f"{f.name}: {e}")

    for err in errors:
        st.error(f"No se pudo leer **{err}**")

    if not dfs:
        return

    # Selector de modo de consolidación
    st.subheader("¿Cómo querés unificar los archivos?")
    mode = st.radio(
        "Modo de consolidación",
        options=[
            "Apilar archivos (misma estructura, uno abajo del otro)",
            "Cruzar por columna clave (unir columnas por ID / Legajo / CUIL)",
        ],
        horizontal=True,
    )

    # Tabla resumen por archivo (aplica a ambos modos)
    summary_rows = []
    for f, df_part in zip(valid_files, dfs):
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

    if mode.startswith("Apilar"):
        # --- MODO 1: APILAR (CONCAT) ---
        df_all = pd.concat(dfs, ignore_index=True, sort=False)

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

        st.divider()
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Archivos leídos", len(dfs))
        m2.metric("Filas totales", len(df_all))
        m3.metric("Filas duplicadas", len(df_dups))
        m4.metric("Celdas vacías", null_cells)

    else:
        # --- MODO 2: CRUZAR POR CLAVE (MERGE) ---
        if len(dfs) < 2:
            st.warning("Subí al menos 2 archivos para poder cruzarlos por columna clave.")
            return

        st.subheader("Seleccioná la columna clave de cada archivo")
        st.caption(
            "Podés elegir columnas con distinto nombre (ej: 'Legajo' en un archivo y 'ID_Empleado' en otro)."
        )

        # Detectar columnas comunes para sugerirlas por defecto
        common_cols = set.intersection(*[set(c for c in d.columns if c != "_Archivo_Origen") for d in dfs])
        default_common = sorted(list(common_cols))[0] if common_cols else None

        selected_keys = []
        cols_ui = st.columns(min(len(dfs), 3))
        for idx, (f, df_part) in enumerate(zip(valid_files, dfs)):
            part_cols = [c for c in df_part.columns if c != "_Archivo_Origen"]
            default_idx = part_cols.index(default_common) if default_common in part_cols else 0
            with cols_ui[idx % len(cols_ui)]:
                chosen = st.selectbox(
                    f"Clave en {f.name}",
                    options=part_cols,
                    index=default_idx,
                    key=f"merge_key_{idx}_{f.name}",
                )
                selected_keys.append(chosen)

        # Preparar cada DataFrame con clave normalizada y sufijos por archivo
        prepared_dfs = []
        for idx, (f, df_part, key_col) in enumerate(zip(valid_files, dfs, selected_keys)):
            temp = df_part.drop(columns=["_Archivo_Origen"], errors="ignore").copy()
            temp["_CLAVE_CRUCE"] = _normalize_key(temp[key_col])
            if key_col != "_CLAVE_CRUCE":
                temp = temp.drop(columns=[key_col])

            # Prefijo corto del archivo para no pisar columnas con el mismo nombre
            short_name = f.name.rsplit(".", 1)[0][:15]
            rename_map = {
                c: f"{c} ({short_name})" for c in temp.columns if c != "_CLAVE_CRUCE"
            }
            temp = temp.rename(columns=rename_map)
            prepared_dfs.append(temp)

        # Hacer el outer merge secuencial
        df_merged = prepared_dfs[0]
        for next_df in prepared_dfs[1:]:
            df_merged = pd.merge(df_merged, next_df, on="_CLAVE_CRUCE", how="outer")

        # Renombrar la columna clave final para que quede prolija
        df_merged = df_merged.rename(columns={"_CLAVE_CRUCE": "Clave_Cruce"})

        # Detectar claves duplicadas en el resultado
        dup_mask = df_merged.duplicated(subset=["Clave_Cruce"], keep=False)
        df_dups = df_merged[dup_mask].copy()
        df_final = df_merged.copy()
        null_cells = int(df_final.isna().sum().sum())

        st.divider()
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Archivos cruzados", len(dfs))
        m2.metric("Registros únicos (filas)", df_final["Clave_Cruce"].nunique())
        m3.metric("Filas con clave duplicada", len(df_dups))
        m4.metric("Celdas vacías", null_cells)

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