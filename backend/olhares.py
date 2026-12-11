"""Edit > Direct each face: o olhar, a cabeca e a emocao de CADA pessoa da foto.

Ligacao dos nos do workflow "Multiple Dynamic Eyelines" (FlorenceEyelineDynamic, um no
personalizado instalado no ComfyUI desta maquina): o Florence-2 acha as pessoas
("person.", caption_to_phrase_grounding) e o no aplica o ExpressionEditor (Advanced
LivePortrait) em cada recorte, com a borda suavizada. Dois passos:

1. "detectar": ajustes vazios. O no devolve a foto igual e, na saida "ui", as regioes
   (id, rotulo, miniatura em PNG base64) e a "key" (hash da foto + caixas).
2. "aplicar": os ajustes {"key", "rows": {id: {campo: valor}}, "global": {...}}. A key
   precisa ser a da deteccao: o Florence roda sem sorteio (do_sample False), entao as
   caixas saem iguais e a key confere.

Os campos: pupil_x, pupil_y (-15..15), rotate_pitch, rotate_yaw, rotate_roll (-20..20)
e as emocoes (0..100) do no: happy, sad, angry...
"""
import json

import comfy

NOS = ("FlorenceEyelineDynamic", "Florence2Run", "DownloadAndLoadFlorence2Model", "ExpressionEditor")
CAMPOS = ("pupil_x", "pupil_y", "rotate_pitch", "rotate_yaw", "rotate_roll")
EMOCOES = ("happy", "sad", "angry", "worried", "surprised", "afraid", "disgusted", "confused", "skeptical",
           "determined", "serious", "relieved", "amused", "tired", "shocked", "disappointed", "smug", "tender")


async def disponivel() -> dict:
    """Se o motor local tem os nos (o FlorenceEyelineDynamic e personalizado: nem toda maquina tem)."""
    info = await comfy.nos_do_motor()
    if info is None:
        return {"disponivel": False, "motivo": "Your ComfyUI is not responding."}
    faltam = [n for n in NOS if n not in info]
    if faltam:
        return {"disponivel": False, "motivo": "Your ComfyUI is missing: " + ", ".join(faltam)}
    return {"disponivel": True, "motivo": ""}


def limpar_ajustes(texto: str) -> str:
    """So a key, os campos conhecidos e numeros dentro dos limites do no."""
    try:
        bruto = json.loads(texto or "{}")
    except ValueError:
        raise ValueError("ajustes inválidos")
    if not isinstance(bruto, dict):
        raise ValueError("ajustes inválidos")

    def linha(d):
        out = {}
        for k, v in (d or {}).items() if isinstance(d, dict) else []:
            if k in CAMPOS or k in EMOCOES:
                lim = (15 if k.startswith("pupil") else 20) if k in CAMPOS else 100
                out[k] = max(-lim if k in CAMPOS else 0, min(lim, float(v)))
        return out

    linhas = bruto.get("rows") if isinstance(bruto.get("rows"), dict) else {}
    return json.dumps({"key": str(bruto.get("key", ""))[:80],
                       "rows": {str(int(i)): linha(r) for i, r in linhas.items() if str(i).isdigit()},
                       "global": linha(bruto.get("global"))})


def grafo(imagem: str, etapa: str, ajustes: str = "{}", prefixo: str = "editor/olhares", manter: bool = False) -> dict:
    """`manter`: o Florence fica na memoria (previa ao vivo: cada movimento refaz so os rostos)."""
    g = {
        "foto": {"class_type": "LoadImage", "inputs": {"image": imagem}},
        "florence": {"class_type": "DownloadAndLoadFlorence2Model", "inputs": {
            "model": "microsoft/Florence-2-large-ft", "precision": "fp16", "convert_to_safetensors": False}},
        "acha": {"class_type": "Florence2Run", "inputs": {
            "image": ["foto", 0], "florence2_model": ["florence", 0], "text_input": "person.",
            "task": "caption_to_phrase_grounding", "fill_mask": True, "keep_model_loaded": manter,
            "max_new_tokens": 1024, "num_beams": 3, "do_sample": False, "output_mask_select": "", "seed": 1}},
        "olhar": {"class_type": "FlorenceEyelineDynamic", "inputs": {
            "image": ["foto", 0], "data": ["acha", 3],
            "settings": "{}" if etapa == "detectar" else limpar_ajustes(ajustes),
            "padding": 1.15, "feather": 24}},
    }
    if etapa == "detectar":
        # Saida temporaria: so para o no rodar e devolver as regioes na "ui" (nada vai para a galeria).
        g["previa"] = {"class_type": "PreviewImage", "inputs": {"images": ["olhar", 0]}}
    else:
        g["salva"] = {"class_type": "SaveImage", "inputs": {"images": ["olhar", 0], "filename_prefix": prefixo}}
    return g


def regioes(saidas: dict) -> dict:
    """As pessoas achadas: {"key", "regioes": [{"id", "rotulo", "miniatura"}]}."""
    ui = (saidas.get("olhar") or {}).get("eyeline_regions") or []
    if not ui:
        return {"key": "", "regioes": []}
    p = ui[0]
    return {"key": p.get("key", ""),
            "regioes": [{"id": r["id"], "rotulo": r.get("label") or "Person", "miniatura": r["thumbnail"]}
                        for r in p.get("regions", [])]}
