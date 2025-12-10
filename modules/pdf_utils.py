import io
import csv
from typing import Optional

import pandas as pd
from PyPDF2 import PdfReader

from .ollama_client import modelo_gpt


def _normalizar_csv_llama(csv_text: str,
                          expected_headers=("Description", "Area", "UOM")
                          ) -> Optional[pd.DataFrame]:
    """
    Limpia el CSV devuelto por la IA y lo convierte a DataFrame.

    - Elimina líneas sin coma o con ```.
    - Fuerza el header a Description,Area,UOM.
    - Ajusta filas con columnas de más o de menos.
    """
    lines = [
        line for line in csv_text.splitlines()
        if "," in line and "```" not in line
    ]
    if not lines:
        return None

    # Si no empieza con el header esperado, lo forzamos
    header = ",".join(expected_headers)
    if header.lower() not in lines[0].lower():
        # descartamos todo antes de la primera línea con "Description"
        idx = None
        for i, line in enumerate(lines):
            if "description" in line.lower():
                idx = i
                break
        if idx is not None:
            lines = lines[idx:]
        # reemplazamos el header por el esperado
        lines[0] = header

    # Normalizar número de columnas
    cleaned_rows = []
    reader = csv.reader(lines)
    for row in reader:
        if not row:
            continue
        # recortar o rellenar
        if len(row) > len(expected_headers):
            row = row[: len(expected_headers)]
        elif len(row) < len(expected_headers):
            row += [""] * (len(expected_headers) - len(row))
        cleaned_rows.append(row)

    if not cleaned_rows:
        return None

    df = pd.DataFrame(cleaned_rows[1:], columns=cleaned_rows[0])
    return df


def leer_pdf_a_df(uploaded_file) -> pd.DataFrame:
    """
    IA #1: lee un PDF y devuelve un DataFrame con columnas:
    Description, Area, UOM.

    Usa Llama3 vía Ollama para convertir el texto a CSV.
    """
    try:
        reader = PdfReader(uploaded_file)
        full_text = ""
        for page in reader.pages:
            txt = page.extract_text() or ""
            full_text += txt + "\n"

        # limitamos tamaño (por seguridad de contexto)
        full_text = full_text[:8000]

        prompt = f"""
Actúa como un experto en estimados de construcción.

Tienes el siguiente TEXTO extraído de un PDF de planos o estimados.
Tu tarea es detectar la TABLA con los ítems de construcción y devolverla
EXCLUSIVAMENTE en formato CSV con esta estructura EXPLÍCITA:

Description,Area,UOM

REGLAS MUY ESTRICTAS:
- NO escribas comentarios, títulos, ni explicación.
- NO uses markdown (nada de ```).
- NO agregues columnas adicionales.
- Description: texto corto del ítem (ejemplo: Asphalt Pavement (Heavy Duty)).
- Area: número + opcional sufijo (ej: 10000 SF, 200 SFT, 150 LF). Si hay letras,
        déjalas tal cual (ej: "10000 sqt").
- UOM: unidad principal en mayúsculas simples: SF, LF, CY, etc. Si no se
       identifica, deja la celda vacía.

TEXTO:
{full_text}
"""

        resp = modelo_gpt.generate_content(prompt)
        raw_csv = resp.text.strip()

        df = _normalizar_csv_llama(raw_csv)
        if df is None:
            return pd.DataFrame(columns=["Description", "Area", "UOM"])

        return df

    except Exception:
        return pd.DataFrame(columns=["Description", "Area", "UOM"])
