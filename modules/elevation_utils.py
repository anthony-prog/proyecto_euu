from typing import Tuple, List

import pandas as pd
import numpy as np


ELEMENTOS_ELEVACION = [
    "Grabbing and organics [USUALLY 4 inc]",
    "Site grade preparation",
    "Subgrade LBR 40",
    "base material [limerock base provided by plans, usually 8 inch]",
    "Asphalt first lift",
    "prime material [no thickness]",
    "surface meterial [no thickness]",
]


def crear_delta_template() -> pd.DataFrame:
    """
    Tabla superior del PASO 3:
    Existing EL, Proposed EL, Delta (ft).
    """
    df = pd.DataFrame(
        {
            "Existing_EL_ft": [0.0],
            "Proposed_EL_ft": [0.0],
            "Delta_ft": [0.0],
        }
    )
    return df


def crear_elevacion_template(asphalt_area: float = 0.0,
                             default_waste: float = 20.0) -> pd.DataFrame:
    """
    Tabla inferior del PASO 3.
    Solo estos 7 elementos (estándar).
    Las celdas que el usuario debe editar son:
    - Have_YN
    - IncludedDepth_ft
    - Area_SFT
    - WasteFactor_pct
    """
    # Espesores sugeridos (en pies) salvo los de "no thickness" y Site grade
    thickness_ft_sugeridos = [
        4.0 / 12.0,  # grabbing and organics
        0.0,         # site grade (se calcula o lo pone el usuario)
        1.0,         # subgrade LBR 40
        8.0 / 12.0,  # base material
        1.0 / 12.0,  # asphalt first lift
        0.0,         # prime material
        0.0,         # surface material
    ]

    area_sugerida = asphalt_area if asphalt_area > 0 else 0.0

    data = {
        "Description": ELEMENTOS_ELEVACION,
        "Have_YN": ["Y"] * len(ELEMENTOS_ELEVACION),
        "IncludedDepth_ft": thickness_ft_sugeridos,
        "Area_SFT": [area_sugerida] * len(ELEMENTOS_ELEVACION),
        "Units": ["CY", "CY", "CY", "CY", "TONS", "CY", "CY"],
        "WasteFactor_pct": [default_waste] * len(ELEMENTOS_ELEVACION),
        "Volume_CY": [0.0] * len(ELEMENTOS_ELEVACION),
        "FinalVolume_CY": [0.0] * len(ELEMENTOS_ELEVACION),
    }

    df = pd.DataFrame(data)
    return df


def calcular_impacto_elevacion(
    df_delta: pd.DataFrame, df_elems: pd.DataFrame
) -> Tuple[pd.DataFrame, pd.DataFrame, float]:
    """
    Recalcula PASO 3:

    - Delta_ft = Proposed_EL_ft - Existing_EL_ft
    - Para cada elemento activo (Have_YN == 'Y'):
        Volume_CY = Area_SFT * IncludedDepth_ft / 27
        FinalVolume_CY = Volume_CY * (1 + WasteFactor_pct/100)

    Devuelve:
        (df_elems_result, df_delta_actualizado, suma_included_depths_activos)
    """
    df_delta = df_delta.copy()
    df_elems = df_elems.copy()

    # Delta
    try:
        existing = float(df_delta.loc[0, "Existing_EL_ft"])
        proposed = float(df_delta.loc[0, "Proposed_EL_ft"])
    except Exception:
        existing = 0.0
        proposed = 0.0

    delta_ft = proposed - existing
    df_delta.loc[0, "Delta_ft"] = round(delta_ft, 4)

    # Normalizamos tipos
    df_elems["Have_YN"] = df_elems["Have_YN"].astype(str)
    df_elems["IncludedDepth_ft"] = pd.to_numeric(
        df_elems["IncludedDepth_ft"], errors="coerce"
    ).fillna(0.0)
    df_elems["Area_SFT"] = pd.to_numeric(
        df_elems["Area_SFT"], errors="coerce"
    ).fillna(0.0)
    df_elems["WasteFactor_pct"] = pd.to_numeric(
        df_elems["WasteFactor_pct"], errors="coerce"
    ).fillna(0.0)

    mask_activos = df_elems["Have_YN"].str.upper().eq("Y")
    suma_included = float(df_elems.loc[mask_activos, "IncludedDepth_ft"].sum())

    # Volúmenes
    volume_cy = (df_elems["Area_SFT"] * df_elems["IncludedDepth_ft"]) / 27.0
    final_cy = volume_cy * (1.0 + df_elems["WasteFactor_pct"] / 100.0)

    df_elems["Volume_CY"] = volume_cy.round(4)
    df_elems["FinalVolume_CY"] = final_cy.round(4)

    return df_elems, df_delta, suma_included
