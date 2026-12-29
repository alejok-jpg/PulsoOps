import io
import pandas as pd
import streamlit as st


def _read_file(uploaded_file) -> pd.DataFrame:
    name = uploaded_file.name.lower()
    if name.endswith(".csv"):
        try:
            df = pd.read_csv(uploaded_file)
        except Exception:
            uploaded_file.seek(0)
            df = pd.read_csv(uploaded_file, sep=";")
    else:
        df = pd.read_excel(uploaded_file)

    df.columns = [str(c).strip() for c in df.columns]
    return df


def _to_excel_summary(df_filtered: pd.DataFrame, df_grouped: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_grouped.to_excel(writer, sheet_name="Resumen_KPIs", index=False)
        df_filtered.to_excel(writer, sheet_name="Datos_Filtrados", index=False)
    output.seek(0)
    return output.getvalue()


def render_tablero_kpis(client_name: str):
    st.markdown(
        "Subí una planilla **Excel (`.xlsx` / `.xls`) o `.csv`** con tus datos operativos "
        "(ventas, cobranzas, tickets, gastos) para generar un tablero ejecutivo al instante."
    )

    uploaded_file = st.file_uploader(
        "Seleccioná tu archivo de datos",
        type=["xlsx", "xls", "csv"],
        key="kpi_uploader",
    )

    if not uploaded_file:
        st.info("Esperando archivo. Todo se procesa en memoria y nada queda guardado.")
        return

    try:
        df = _read_file(uploaded_file)
    except Exception as e:
        st.error(f"No se pudo leer el archivo: {e}")
        return

    if df.empty:
        st.warning("El archivo no tiene filas para analizar.")
        return

    # Identificación automática de columnas
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    cat_cols = df.select_dtypes(exclude="number").columns.tolist()

    if not numeric_cols:
        st.warning("No se encontraron columnas numéricas para calcular KPIs.")
        st.dataframe(df.head(50), use_container_width=True)
        return

    st.subheader("Configuración del tablero")
    c1, c2, c3 = st.columns(3)
    with c1:
        metric_col = st.selectbox("Indicador / Columna numérica (KPI)", options=numeric_cols)
    with c2:
        group_col = st.selectbox(
            "Agrupar por (Categoría)",
            options=cat_cols if cat_cols else ["Sin categoría"],
        )
    with c3:
        agg_func = st.selectbox(
            "Tipo de cálculo",
            options=["Suma", "Promedio", "Cantidad"],
        )

    # Filtro opcional por categoría
    df_filtered = df.copy()
    if group_col != "Sin categoría":
        unique_vals = sorted(df[group_col].dropna().astype(str).unique().tolist())
        if 1 < len(unique_vals) <= 50:
            selected_vals = st.multiselect(
                f"Filtrar por **{group_col}** (vacío = todos)",
                options=unique_vals,
            )
            if selected_vals:
                df_filtered = df_filtered[df_filtered[group_col].astype(str).isin(selected_vals)]

    if df_filtered.empty:
        st.warning("No hay datos para los filtros seleccionados.")
        return

    # KPIs principales
    serie = df_filtered[metric_col].dropna()
    total_val = serie.sum()
    avg_val = serie.mean() if not serie.empty else 0
    max_val = serie.max() if not serie.empty else 0

    st.divider()
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Registros", f"{len(df_filtered):,}")
    k2.metric(f"Total {metric_col}", f"{total_val:,.2f}")
    k3.metric(f"Promedio {metric_col}", f"{avg_val:,.2f}")
    k4.metric(f"Máximo {metric_col}", f"{max_val:,.2f}")

    # Agrupamiento para gráfico y tabla resumen
    if group_col != "Sin categoría":
        if agg_func == "Suma":
            df_grouped = (
                df_filtered.groupby(group_col, dropna=False)[metric_col]
                .sum()
                .reset_index()
                .sort_values(by=metric_col, ascending=False)
            )
        elif agg_func == "Promedio":
            df_grouped = (
                df_filtered.groupby(group_col, dropna=False)[metric_col]
                .mean()
                .reset_index()
                .sort_values(by=metric_col, ascending=False)
            )
        else:
            df_grouped = (
                df_filtered.groupby(group_col, dropna=False)[metric_col]
                .count()
                .reset_index()
                .sort_values(by=metric_col, ascending=False)
            )

        st.divider()
        tab1, tab2 = st.tabs(["📊 Gráfico por categoría", "📋 Tabla resumen"])
        with tab1:
            st.caption(f"{agg_func} de **{metric_col}** agrupado por **{group_col}** (Top 15)")
            chart_data = df_grouped.head(15).set_index(group_col)[[metric_col]]
            st.bar_chart(chart_data)
        with tab2:
            st.dataframe(df_grouped, use_container_width=True)
    else:
        df_grouped = pd.DataFrame(
            {
                "Metrica": ["Registros", "Total", "Promedio", "Maximo"],
                "Valor": [len(df_filtered), total_val, avg_val, max_val],
            }
        )

    # Descarga del resumen en Excel
    st.divider()
    excel_bytes = _to_excel_summary(df_filtered, df_grouped)
    safe_client = client_name.replace(" ", "_").lower()
    st.download_button(
        label="⬇️ Descargar Resumen de KPIs en Excel",
        data=excel_bytes,
        file_name=f"pulsoops_kpis_{safe_client}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True,
    )