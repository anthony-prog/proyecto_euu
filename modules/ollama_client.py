import requests
import json


class LocalLlamaModel:
    """
    Cliente simple para conectarse a Ollama vía HTTP.
    Emula el método .generate_content(prompt) de Gemini.
    """

    def __init__(self, model_name: str = "llama3",
                 api_url: str = "http://localhost:11434/api/generate"):
        self.model_name = model_name
        self.api_url = api_url

    def generate_content(self, prompt: str):
        """
        Envia el prompt al modelo y devuelve un objeto con atributo .text
        (igual que Gemini).
        """
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.1  # baja creatividad, más precisión
            },
        }
        try:
            resp = requests.post(self.api_url, json=payload, timeout=300)
            resp.raise_for_status()
            data = resp.json()
            text = data.get("response", "")

        except Exception as e:
            text = f"ERROR_OLLAMA: {e}"

        class Resp:
            def __init__(self, t: str):
                self.text = t

        return Resp(text)


# Instancia global reutilizable
modelo_gpt = LocalLlamaModel("llama3")


def limpiar_respuesta_json(text_raw: str) -> str:
    """
    Intenta extraer un JSON válido desde una respuesta que puede venir
    con ```json ... ``` u otro texto alrededor.
    """
    if not text_raw:
        return ""

    text = text_raw.strip()

    # Recortar bloques de código tipo ```json ... ```
    if "```json" in text.lower():
        partes = text.split("```")
        # nos quedamos con lo que parece JSON
        candidatos = [p for p in partes if "{" in p or "[" in p]
        if candidatos:
            text = candidatos[0]
    elif "```" in text:
        partes = text.split("```")
        candidatos = [p for p in partes if "{" in p or "[" in p]
        if candidatos:
            text = candidatos[0]

    # Recortar posible texto antes/después del JSON
    # Buscamos el primer [ o { y el último ] o }
    start = min(
        [i for i in [text.find("["), text.find("{")] if i != -1] or [0]
    )
    end_bracket = text.rfind("]")
    end_brace = text.rfind("}")
    end_candidates = [e for e in [end_bracket, end_brace] if e != -1]
    end = max(end_candidates) if end_candidates else len(text) - 1

    return text[start : end + 1].strip()
