from typing import Tuple

import pandas as pd


LINEAR_UNITS = {"LF", "LFT", "MLF", "M", "ML"}


def _normalizar_nombre_col(col: str) -> str:
    return col.strip().lower()


def preparar_dataframe_volumen(df_raw: pd.DataFrame) -> Tuple[pd.DataFrame, bool]:
    """
    IA #2 – normaliza el DataFrame de entrada para que tenga:
    Description, Area, UOM, Thickness_in, WasteFactor_pct

    Devuelve:
        (df_preparado, only_linear)
    donde only_linear = True si TODAS las UOM son lineales (LF, etc.).
    """
    if df_raw is None or df_raw.empty:
        df = pd.DataFrame(columns=["Description", "Area", "UOM"])
    else:
        df = df_raw.copy()

    # Normalizamos nombres
    df.columns = [_normalizar_nombre_col(c) for c in df.columns]

    # ---- Buscar columna Description ----
    desc_col = None
    for candidate in ["description", "subject", "item"]:
        for c in df.columns:
            if candidate in c:
                desc_col = c
                break
        if desc_col:
            break
    if desc_col is None:
        desc_col = df.columns[0]

    # ---- Buscar columna Area (cantidad) ----
    area_col = None
    for candidate in ["area", "qty", "quantity", "comments"]:
        for c in df.columns:
            if candidate in c:
                area_col = c
                break
        if area_col:
            break
    if area_col is None:
        area_col = df.columns[1] if len(df.columns) > 1 else desc_col

    # ---- Buscar UOM ----
    uom_col = None
    for candidate in ["uom", "unit"]:
        for c in df.columns:
            if candidate in c:
                uom_col = c
                break
        if uom_col:
            break

    # Construimos tabla estándar
    out = pd.DataFrame()
    out["Description"] = df[desc_col].astype(str)

    # Área puede venir con texto (ej: "10000 sqt"), no limpiamos todo, solo
    # guardamos el raw y a la vez interpretamos un número
    out["Area_raw"] = df[area_col].astype(str)

    # Intentamos sacar número (primer número encontrado)
    numeric_area = (
        out["Area_raw"]
        .str.extract(r"([-+]?\d*\.?\d+)", expand=False)
        .astype(float)
    )
    out["Area"] = numeric_area.fillna(0.0)

    if uom_col is not None:
        uom = df[uom_col].astype(str).str.upper().str.strip()
    else:
        # Si el texto del área contiene SF o LF aprovechamos
        def infer_uom(s: str) -> str:
            s_up = s.upper()
            if "LF" in s_up:
                return "LF"
            if "SF" in s_up or "SFT" in s_up or "SQFT" in s_up:
                return "SF"
            return ""

        uom = out["Area_raw"].apply(infer_uom)

    out["UOM"] = uom

    # Columnas de cálculo
    out["Thickness_in"] = 0.0
    out["WasteFactor_pct"] = 0.0
    out["Volume_CY"] = 0.0
    out["TotalVolume_CY"] = 0.0
    out["Unit"] = "CY"

    # ¿Solo unidades lineales?
    uom_set = set(out["UOM"].dropna().astype(str).str.upper().str.strip())
    only_linear = bool(uom_set) and uom_set.issubset(LINEAR_UNITS)

    return out, only_linear


def calcular_tabla_volumen(df: pd.DataFrame, only_linear: bool) -> pd.DataFrame:
    """
    Calcula Volume_CY y TotalVolume_CY si el ítem NO es lineal.

    - Si only_linear == True → deja Volume_CY y TotalVolume_CY = 0
      (se usará solo para costos por LF en el paso 5).
    """
    df = df.copy()

    if only_linear:
        df["Volume_CY"] = 0.0
        df["TotalVolume_CY"] = 0.0
        df["Unit"] = df["UOM"].replace("", "LF")
        return df

    area = pd.to_numeric(df["Area"], errors="coerce").fillna(0.0)
    thickness_ft = pd.to_numeric(df["Thickness_in"], errors="coerce").fillna(0.0) / 12.0
    waste = pd.to_numeric(df["WasteFactor_pct"], errors="coerce").fillna(0.0) / 100.0

    volume_cy = (area * thickness_ft) / 27.0
    total_cy = volume_cy * (1.0 + waste)

    df["Volume_CY"] = volume_cy.round(4)
    df["TotalVolume_CY"] = total_cy.round(4)
    df["Unit"] = "CY"

    return df
