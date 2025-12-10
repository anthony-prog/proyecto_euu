import os
from typing import List

import streamlit as st
import pandas as pd

from modules.pdf_utils import leer_pdf_a_df
from modules.volume_utils import preparar_dataframe_volumen, calcular_tabla_volumen
from modules.elevation_utils import (
    crear_delta_template,
    crear_elevacion_template,
    calcular_impacto_elevacion,
)
from modules.cost_utils import generar_costos_con_ia


# ============================================================
# ESTADO GLOBAL
# ============================================================


def init_session_state():
    defaults = {
        "step": 1,
        "raw_df": None,
        "only_linear": False,
        "volume_df": None,
        "use_elevation": False,
        "delta_df": crear_delta_template(),
        "elev_elem_df": None,
        "elevation_scenarios": [],  # lista de DataFrames
        "project_info": {},
        "consolidated_volume": None,
        "cost_df": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


# ============================================================
# APP
# ============================================================


def main():
    st.set_page_config(
        page_title="Auto-Takeoff AI (Llama3)",
        layout="wide",
        page_icon="🏗️",
    )
    init_session_state()

    pasos = {
        1: "1️⃣ Cargar archivo (IA #1)",
        2: "2️⃣ Área vs Volumen (IA #2)",
        3: "3️⃣ Elevación (IA #3 – opcional)",
        4: "4️⃣ Info del proyecto (IA #4)",
        5: "5️⃣ Resultados y costos",
    }

    step = st.sidebar.radio(
        "Paso",
        options=list(pasos.keys()),
        index=st.session_state["step"] - 1,
        format_func=lambda x: pasos[x],
    )
    st.session_state["step"] = step

    # -------------------- PASO 1 -----------------------------
    if step == 1:
        st.header(pasos[1])
        st.write("Sube un archivo PDF, CSV o Excel. IA #1 extraerá los ítems.")

        uploaded = st.file_uploader(
            "Sube PDF, CSV o Excel", type=["pdf", "csv", "xlsx", "xls"]
        )

        if uploaded is not None:
            ext = os.path.splitext(uploaded.name)[1].lower()

            if ext == ".pdf":
                with st.spinner("Leyendo PDF con IA..."):
                    df = leer_pdf_a_df(uploaded)
            elif ext == ".csv":
                df = pd.read_csv(uploaded)
            else:
                df = pd.read_excel(uploaded)

            st.session_state["raw_df"] = df

            st.subheader("Items detectados")
            st.dataframe(df, use_container_width=True)

            if not df.empty:
                if st.button("Ir al Paso 2 ➡️"):
                    st.session_state["step"] = 2
                    st.rerun()

    # -------------------- PASO 2 -----------------------------
    if step == 2:
        st.header(pasos[2])

        if st.session_state["raw_df"] is None or st.session_state["raw_df"].empty:
            st.warning("Primero completa el Paso 1 (cargar archivo).")
            return

        df_prep, only_linear = preparar_dataframe_volumen(st.session_state["raw_df"])
        st.session_state["only_linear"] = only_linear

        st.info(
            "Completa los espesores (Thickness_in, en pulgadas) y el waste "
            "(WasteFactor_pct, en %). La columna Area ya viene del input."
        )

        editable_cols = ["Description", "Area", "UOM", "Thickness_in", "WasteFactor_pct"]
        edited = st.data_editor(
            df_prep[editable_cols],
            num_rows="dynamic",
            use_container_width=True,
            key="editor_paso2",
        )

        df_prep[editable_cols] = edited[editable_cols]
        df_vol = calcular_tabla_volumen(df_prep, only_linear)
        st.session_state["volume_df"] = df_vol

        st.subheader("Resultado con fórmulas aplicadas")
        st.dataframe(df_vol, use_container_width=True)

        st.download_button(
            "⬇ Descargar tabla de volumen (CSV)",
            df_vol.to_csv(index=False).encode("utf-8"),
            "volume_step2.csv",
            "text/csv",
        )

        if only_linear:
            st.warning(
                "Todos los ítems están en unidades lineales (LF). "
                "No aplica cálculo de volumen ni elevación. "
                "Se saltará directamente a costos."
            )
            if st.button("Ir al Paso 4 ➡️"):
                st.session_state["use_elevation"] = False
                st.session_state["step"] = 4
                st.rerun()
        else:
            st.markdown("---")
            st.subheader("¿Tienes elementos impactados por elevación? (Asphalt Pavement)")
            respuesta = st.radio(
                "Solo se aplica al ítem Asphalt Pavement.",
                options=["No", "Sí"],
                horizontal=True,
            )
            st.session_state["use_elevation"] = respuesta == "Sí"

            if st.button("Continuar ➡️"):
                st.session_state["step"] = 3 if st.session_state["use_elevation"] else 4
                st.rerun()

    # -------------------- PASO 3 -----------------------------
    if step == 3:
        st.header(pasos[3])

        if not st.session_state.get("use_elevation", False):
            st.info(
                "Has indicado que no tienes elementos impactados por elevación. "
                "Puedes ir al Paso 4."
            )
            if st.button("Ir al Paso 4 ➡️"):
                st.session_state["step"] = 4
                st.rerun()
            return

        if st.session_state["volume_df"] is None:
            st.warning("Primero completa el Paso 2.")
            return

        # Buscar área del Asphalt Pavement para sugerirla en la tabla
        vol_df = st.session_state["volume_df"]
        mask_asphalt = vol_df["Description"].str.contains(
            "asphalt pavement", case=False, na=False
        )
        asphalt_area = 0.0
        if mask_asphalt.any():
            asphalt_area = float(vol_df.loc[mask_asphalt, "Area"].iloc[0])
            st.info(
                f"Se detectó Asphalt Pavement con área aproximada: {asphalt_area:.2f} SF."
            )
        else:
            st.warning(
                "No se detectó un ítem que contenga 'Asphalt Pavement'. "
                "Puedes usar el PASO 3 igualmente, pero recuerda que el estándar "
                "B solo aplica a Asphalt Pavement."
            )

        col1, col2 = st.columns([1, 2])

        # ----- Tabla de Delta -----
        with col1:
            st.markdown("### Elevación (tabla superior)")
            delta_edit = st.data_editor(
                st.session_state["delta_df"],
                hide_index=True,
                use_container_width=True,
                key="delta_editor",
            )
            # recalcular Delta
            _, delta_actualizada, _ = calcular_impacto_elevacion(
                delta_edit, crear_elevacion_template()
            )
            st.session_state["delta_df"] = delta_actualizada
            st.dataframe(delta_actualizada, hide_index=True, use_container_width=True)

        # ----- Tabla de elementos -----
        with col2:
            st.markdown("### Elementos impactados por la elevación (tabla inferior)")
            if st.session_state["elev_elem_df"] is None:
                st.session_state["elev_elem_df"] = crear_elevacion_template(
                    asphalt_area=asphalt_area, default_waste=20.0
                )

            elev_edit = st.data_editor(
                st.session_state["elev_elem_df"],
                hide_index=True,
                num_rows="fixed",
                use_container_width=True,
                key="elev_editor",
            )

            df_elev_res, df_delta_res, suma_included = calcular_impacto_elevacion(
                st.session_state["delta_df"], elev_edit
            )
            st.session_state["elev_elem_df"] = df_elev_res
            st.session_state["delta_df"] = df_delta_res

            st.success(
                f"Delta (ft): {df_delta_res.loc[0, 'Delta_ft']}  |  "
                f"Suma IncludedDepth activos: {suma_included:.4f} ft"
            )

            st.dataframe(
                df_elev_res[
                    [
                        "Description",
                        "Have_YN",
                        "IncludedDepth_ft",
                        "Area_SFT",
                        "Units",
                        "WasteFactor_pct",
                        "Volume_CY",
                        "FinalVolume_CY",
                    ]
                ],
                use_container_width=True,
            )

        st.markdown("---")
        c1, c2 = st.columns(2)
        if c1.button("➕ Guardar este escenario"):
            st.session_state["elevation_scenarios"].append(
                st.session_state["elev_elem_df"].copy()
            )
            st.toast("Escenario guardado.")

        if c2.button("Guardar y pasar al Paso 4 ➡️"):
            if not st.session_state["elevation_scenarios"]:
                st.session_state["elevation_scenarios"].append(
                    st.session_state["elev_elem_df"].copy()
                )
            st.session_state["step"] = 4
            st.rerun()

    # -------------------- PASO 4 -----------------------------
    if step == 4:
        st.header(pasos[4])

        pi = st.session_state["project_info"]

        col1, col2 = st.columns(2)
        with col1:
            tipo = st.text_area(
                "Tipo de proyecto",
                value=pi.get("type", ""),
                placeholder="Ej: Construcción de pavimento exterior para hospital...",
            )
            scope = st.text_area(
                "Alcance (scope)",
                value=pi.get("scope", ""),
                placeholder="Describe brevemente qué parte del proyecto se está estimando...",
            )
        with col2:
            part = st.text_input(
                "Parte específica a estimar",
                value=pi.get("part", ""),
                placeholder="Ej: Pavimento de estacionamiento y accesos vehiculares",
            )
            loc = st.text_input(
                "Localización (Ciudad, País)",
                value=pi.get("loc", ""),
                placeholder="Ej: Lima, Perú",
            )

        st.session_state["project_info"] = {
            "type": tipo,
            "scope": scope,
            "part": part,
            "loc": loc,
        }

        st.success("Información del proyecto guardada.")

        if st.button("Ir al Paso 5 ➡️"):
            st.session_state["step"] = 5
            st.rerun()

    # -------------------- PASO 5 -----------------------------
    if step == 5:
        st.header(pasos[5])

        vol_df = st.session_state.get("volume_df")
        elev_scenarios: List[pd.DataFrame] = st.session_state.get(
            "elevation_scenarios", []
        )

        if vol_df is None or vol_df.empty:
            st.warning("No hay datos de volumen del Paso 2.")
            return

        frames = []

        # Si hay escenarios de elevación, ignoramos el Asphalt Pavement original
        df_vol = vol_df.copy()
        if elev_scenarios:
            mask_asphalt = df_vol["Description"].str.contains(
                "asphalt pavement", case=False, na=False
            )
            df_vol = df_vol.loc[~mask_asphalt]

        if not df_vol.empty:
            base = df_vol[["Description", "TotalVolume_CY"]].copy()
            base.rename(columns={"TotalVolume_CY": "Volume_CY"}, inplace=True)
            base["Source"] = "Step 2"
            frames.append(base)

        for i, df_sc in enumerate(elev_scenarios, start=1):
            dfe = df_sc[["Description", "FinalVolume_CY"]].copy()
            dfe.rename(columns={"FinalVolume_CY": "Volume_CY"}, inplace=True)
            dfe["Source"] = f"Elevation scenario {i}"
            frames.append(dfe)

        if not frames:
            st.error("No hay volúmenes para consolidar.")
            return

        df_all = pd.concat(frames, ignore_index=True)
        df_consolidado = (
            df_all.groupby("Description", as_index=False)["Volume_CY"].sum()
        )
        df_consolidado["Volume_CY"] = df_consolidado["Volume_CY"].round(4)
        st.session_state["consolidated_volume"] = df_consolidado

        st.subheader("📦 Volumen total consolidado")
        st.dataframe(df_consolidado, use_container_width=True)

        st.markdown("---")
        st.subheader("💰 Módulo de costos")

        if st.button("Calcular costos con IA (Llama3)"):
            with st.spinner("Consultando IA para sugerir costos unitarios..."):
                df_cost = generar_costos_con_ia(
                    st.session_state["project_info"], df_consolidado
                )
                st.session_state["cost_df"] = df_cost

        if st.session_state["cost_df"] is not None:
            df_cost = st.session_state["cost_df"]

            editable = st.data_editor(
                df_cost,
                num_rows="dynamic",
                use_container_width=True,
                key="cost_editor",
            )

            # recalcular total por si el usuario cambió el UnitCost
            editable["UnitCost"] = pd.to_numeric(
                editable["UnitCost"], errors="coerce"
            ).fillna(0.0)
            editable["TotalCost"] = (
                editable["UnitCost"]
                * pd.to_numeric(editable["Volume_CY"], errors="coerce").fillna(0.0)
            )
            st.session_state["cost_df"] = editable

            st.subheader("Resultado final de costos")
            st.dataframe(editable, use_container_width=True)

            total_proyecto = float(editable["TotalCost"].sum())
            st.metric("COSTO TOTAL DEL PROYECTO (aprox.)", f"${total_proyecto:,.2f}")

            st.download_button(
                "⬇ Descargar estimación final (CSV)",
                editable.to_csv(index=False).encode("utf-8"),
                "estimacion_final.csv",
                "text/csv",
            )
        else:
            st.info(
                "Pulsa el botón **'Calcular costos con IA (Llama3)'** para generar "
                "los costos unitarios y totales."
            )


if __name__ == "__main__":
    main()
