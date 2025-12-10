import json
import pandas as pd

from .ollama_client import modelo_gpt, limpiar_respuesta_json


def generar_costos_con_ia(project_info: dict,
                          df_consolidado: pd.DataFrame) -> pd.DataFrame:
    """
    IA #4 – genera UnitCost y Unit usando Llama3.

    df_consolidado debe tener:
      - Description
      - Volume_CY  (usado como cantidad base para el costo)

    Devuelve un DataFrame con columnas extra:
      - UnitCost
      - Unit
      - TotalCost
    """
    if df_consolidado is None or df_consolidado.empty:
        return pd.DataFrame()

    csv_data = df_consolidado.to_csv(index=False)

    prompt = f"""
Actúa como un estimador profesional de construcción (Quantity Surveyor).

Tienes la siguiente información del proyecto (JSON):
{json.dumps(project_info, indent=2, ensure_ascii=False)}

Y la siguiente tabla de cantidades (CSV):
{csv_data}

La columna "Volume_CY" representa la cantidad (en yardas cúbicas u otra unidad
adecuada según el ítem; si es lineal, es la cantidad en su unidad).

Tu tarea:
- Para cada fila, asigna un costo unitario realista en dólares estadounidenses.
- Genera SOLO un JSON con una lista de objetos, uno por ítem, con este formato:

[
  {{
    "Description": "texto EXACTAMENTE igual a la columna Description",
    "UnitCost": 12.34,
    "Unit": "USD/CY"
  }}
]

Reglas:
- NO escribas explicación, ni texto fuera del JSON.
- Si no estás seguro del valor, da un número aproximado razonable.
"""

    resp = modelo_gpt.generate_content(prompt)
    raw = resp.text
    clean = limpiar_respuesta_json(raw)

    try:
        data = json.loads(clean)
        df_cost = pd.DataFrame(data)
    except Exception:
        # fallback: unit cost 0
        df_cost = pd.DataFrame(
            {
                "Description": df_consolidado["Description"],
                "UnitCost": 0.0,
                "Unit": "USD/CY",
            }
        )

    df_merge = df_consolidado.merge(df_cost, on="Description", how="left")
    df_merge["UnitCost"] = pd.to_numeric(
        df_merge["UnitCost"], errors="coerce"
    ).fillna(0.0)
    df_merge["TotalCost"] = (
        df_merge["UnitCost"] * pd.to_numeric(df_merge["Volume_CY"], errors="coerce")
    ).fillna(0.0)

    return df_merge
