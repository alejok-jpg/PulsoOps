import calendar
import datetime as dt
import io
import pandas as pd
import streamlit as st


def _is_business_day(d: dt.date, holidays: set[dt.date]) -> bool:
    return d.weekday() < 5 and d not in holidays


def _previous_business_day(d: dt.date, holidays: set[dt.date]) -> dt.date:
    while not _is_business_day(d, holidays):
        d -= dt.timedelta(days=1)
    return d


def _subtract_business_days(d: dt.date, n: int, holidays: set[dt.date]) -> dt.date:
    cur = d
    remaining = n
    while remaining > 0:
        cur -= dt.timedelta(days=1)
        if _is_business_day(cur, holidays):
            remaining -= 1
    return cur


def _parse_holidays(raw_text: str) -> set[dt.date]:
    holidays = set()
    for line in raw_text.splitlines():
        item = line.strip()
        if not item:
            continue
        try:
            holidays.add(dt.date.fromisoformat(item))
        except ValueError:
            pass
    return holidays


def _to_excel_calendar(df_cal: pd.DataFrame, df_resumen: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_cal.to_excel(writer, sheet_name="Calendario_Anual", index=False)
        df_resumen.to_excel(writer, sheet_name="Resumen_Mensual", index=False)
    output.seek(0)
    return output.getvalue()


def render_calendarios(client_name: str):
    st.markdown(
        "Generá un **calendario anual de vencimientos o cierres operativos** con ajuste automático "
        "a días hábiles, feriados y cálculo regresivo de tareas."
    )

    st.subheader("1. Parámetros generales")
    c1, c2, c3 = st.columns(3)
    with c1:
        year = st.number_input("Año", min_value=2025, max_value=2035, value=dt.date.today().year + 1, step=1)
    with c2:
        due_day = st.number_input("Día objetivo de cierre / pago (del mes)", min_value=1, max_value=31, value=30, step=1)
    with c3:
        process_name = st.text_input("Nombre del proceso", value="Cierre Mensual")

    with st.expander("Feriados opcionales (formato AAAA-MM-DD, uno por línea)"):
        raw_holidays = st.text_area(
            "Pegá las fechas de feriados que no sean laborables",
            value=f"{year}-01-01\n{year}-05-01\n{year}-12-25",
            height=110,
        )
    holidays = _parse_holidays(raw_holidays)

    st.subheader("2. Etapas / Tareas previas al cierre")
    default_tasks = pd.DataFrame(
        [
            {"Tarea": "Recepción de novedades / comprobantes", "Dias_Habiles_Antes": 5, "Responsable": "Cliente"},
            {"Tarea": "Procesamiento y control inicial", "Dias_Habiles_Antes": 3, "Responsable": "Analista"},
            {"Tarea": "Revisión y aprobación final", "Dias_Habiles_Antes": 1, "Responsable": "Coordinador"},
            {"Tarea": "Entrega / Pago / Cierre oficial", "Dias_Habiles_Antes": 0, "Responsable": "Tesorería"},
        ]
    )
    tasks_df = st.data_editor(
        default_tasks,
        num_rows="dynamic",
        use_container_width=True,
        key="cal_tasks_editor",
    )

    st.divider()
    if st.button("📅 Generar Calendario Anual", type="primary", use_container_width=True):
        rows = []
        month_names = [
            "", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
            "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
        ]

        for month in range(1, 13):
            last_day = calendar.monthrange(int(year), month)[1]
            target_day = min(int(due_day), last_day)
            raw_due = dt.date(int(year), month, target_day)
            effective_due = _previous_business_day(raw_due, holidays)

            for _, t in tasks_df.iterrows():
                tarea = str(t.get("Tarea", "")).strip()
                if not tarea:
                    continue
                dias_antes = int(t.get("Dias_Habiles_Antes", 0) or 0)
                responsable = str(t.get("Responsable", "")).strip()
                fecha_tarea = (
                    effective_due
                    if dias_antes == 0
                    else _subtract_business_days(effective_due, dias_antes, holidays)
                )
                rows.append(
                    {
                        "Cliente": client_name,
                        "Proceso": process_name,
                        "Mes": month_names[month],
                        "Fecha_Limite": fecha_tarea.isoformat(),
                        "Dia_Semana": fecha_tarea.strftime("%A"),
                        "Tarea": tarea,
                        "Responsable": responsable,
                        "Dias_Habiles_Antes": dias_antes,
                        "Fecha_Cierre_Efectiva": effective_due.isoformat(),
                    }
                )

        if not rows:
            st.warning("Agregá al menos una tarea válida para generar el calendario.")
            return

        df_cal = pd.DataFrame(rows)
        df_resumen = (
            df_cal.groupby(["Mes", "Fecha_Cierre_Efectiva"], sort=False)
            .size()
            .reset_index(name="Cantidad_Tareas")
        )

        m1, m2, m3 = st.columns(3)
        m1.metric("Año generado", int(year))
        m2.metric("Total de hitos", len(df_cal))
        m3.metric("Feriados aplicados", len(holidays))

        tab1, tab2 = st.tabs(["Vista del calendario", "Resumen mensual"])
        with tab1:
            st.dataframe(df_cal, use_container_width=True)
        with tab2:
            st.dataframe(df_resumen, use_container_width=True)

        excel_bytes = _to_excel_calendar(df_cal, df_resumen)
        safe_client = client_name.replace(" ", "_").lower()
        st.download_button(
            label="⬇️ Descargar Calendario en Excel",
            data=excel_bytes,
            file_name=f"pulsoops_calendario_{safe_client}_{int(year)}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )