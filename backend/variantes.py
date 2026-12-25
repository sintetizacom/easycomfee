"""Versoes de um mesmo modelo, pensadas para quem nao sabe o que e VRAM (02/11/2026).

Na tela ha uma chave so, igual em todos os modelos: "Faster" / "Best quality". O app
escolhe sozinho, pela maquina confirmada em Config Models (maquina.salvo):
- a versao padrao de cada modelo;
- o arquivo mais leve (int8) ou o completo (bf16) do FLUX 3, quando os dois existem;
- e esconde a versao que nao cabe na placa (o ACE-Step XL pede ~12 GB).

FLUX 3 Image Klein: base e destilada tem quase o mesmo tamanho e, conforme quem baixou,
ate o mesmo nome; a versao e reconhecida pelo TAMANHO exato (repositorio oficial
black-forest-labs/flux-3-image-klein-comfy). O grafo e montado como sempre e ajustado
aqui (aplicar): vale para gerar, editar com referencias e o Orbit.
- base ("Best quality"): 25 passos, CFG 3,5;
- rapida ("Faster"): a destilada, com os ajustes do template oficial (15 passos, CFG 1, er_sde).
ACE-Step 1.5: turbo ("Faster") ou xl ("Best quality"); ver musica.resolver(preferir_alt=...).
"""
import os
import pathlib
import time

import config

FLUX3 = {
    # (bf16, int8): o app prefere um ou outro pela placa (preferir_leve).
    "base": {"bytes": (11_076_957_072, 5_807_427_339)},
    "rapida": {"bytes": (11_097_404_512, 5_827_874_779), "steps": 15, "cfg": 1.0, "sampler": "er_sde"},
}
FLUX3_NOME_BASE = "flux3_image_klein_bf16.safetensors"  # o nome que os grafos pedem
ROTULOS = {"flux3": {"rapida": "Faster", "base": "Best quality"},
           "ace-step15": {"turbo": "Faster", "xl": "Best quality"}}
ACE_XL_VRAM = 12  # medido em 02/11/2026: pico de 12,2 GB numa placa de 16 GB
LEVE_ABAIXO_DE = 14  # placa com menos que isso: o arquivo int8 do FLUX 3, se existir
_CACHE = {"quando": 0.0, "achados": {}, "leve": None}


def vram() -> float | None:
    """A memoria da placa confirmada em Config Models (None: ainda nao confirmada)."""
    try:
        import maquina
        v = (maquina.salvo() or {}).get("vram_gb")
        return float(v) if v else None
    except Exception:
        return None


def preferir_leve() -> bool:
    v = vram()
    return v is not None and v < LEVE_ABAIXO_DE


def achar_flux3() -> dict[str, str]:
    """{versao: nome relativo em diffusion_models} das versoes do FLUX 3 neste PC."""
    leve = preferir_leve()
    if time.time() - _CACHE["quando"] < 60 and _CACHE["leve"] == leve:
        return _CACHE["achados"]
    raiz = pathlib.Path(config.MODELOS_DIR) / "diffusion_models"
    ordem = (1, 0) if leve else (0, 1)  # qual arquivo vence quando ha bf16 e int8
    por_tamanho = {b: (k, ordem.index(i)) for k, v in FLUX3.items() for i, b in enumerate(v["bytes"])}
    melhor: dict[str, tuple[int, str]] = {}
    if raiz.is_dir():
        for p in raiz.rglob("*.safetensors"):
            try:
                achado = por_tamanho.get(p.stat().st_size)
            except OSError:
                continue
            if achado and (achado[0] not in melhor or achado[1] < melhor[achado[0]][0]):
                melhor[achado[0]] = (achado[1], str(p.relative_to(raiz)).replace("/", os.sep))
    achados = {k: v[1] for k, v in melhor.items()}
    _CACHE.update(quando=time.time(), achados=achados, leve=leve)
    return achados


def padrao(modelo: str, instaladas: set[str]) -> str:
    """A versao que o app usa quando a pessoa nao escolheu: a melhor que cabe na placa."""
    if modelo == "ace-step15":
        v = vram()
        return "xl" if "xl" in instaladas and (v is None or v >= ACE_XL_VRAM + 2) else "turbo"
    return "base" if "base" in instaladas or not instaladas else "rapida"


def _lista(modelo: str, instaladas: set[str], cabe=lambda _id: True) -> dict:
    itens = [{"id": i, "rotulo": r, "instalada": i in instaladas and cabe(i)} for i, r in ROTULOS[modelo].items()]
    return {"versoes": itens, "padrao": padrao(modelo, {i["id"] for i in itens if i["instalada"]})}


def disponiveis(ace_turbo: bool = False, ace_xl: bool = False) -> dict:
    v = vram()
    r = {"flux3": _lista("flux3", set(achar_flux3()))}
    ace = {k for k, ok in (("turbo", ace_turbo), ("xl", ace_xl)) if ok}
    r["ace-step15"] = _lista("ace-step15", ace, cabe=lambda i: i != "xl" or v is None or v >= ACE_XL_VRAM)
    return r


def versao_flux3(pedido) -> str | None:
    """A versao do FLUX 3 que vai rodar: a pedida, se instalada, ou a padrao."""
    achados = achar_flux3()
    pedida = getattr(pedido, "variante", "") or padrao("flux3", set(achados))
    return pedida if pedida in achados else ("base" if "base" in achados else next(iter(achados), None))


def aplicar(g: dict, pedido) -> None:
    """Troca o FLUX 3 do grafo pela versao pedida (ou pela padrao) e acerta os ajustes."""
    unets = [n for n in g.values() if n.get("class_type") == "UNETLoader"
             and str(n["inputs"].get("unet_name", "")).replace("\\", "/").split("/")[-1] == FLUX3_NOME_BASE]
    if not unets:
        return
    achados, versao = achar_flux3(), versao_flux3(pedido)
    if versao is None:
        return  # nenhuma reconhecida pelo tamanho: o grafo fica como esta
    for n in unets:
        n["inputs"]["unet_name"] = achados[versao]
    ajustes = FLUX3[versao]
    if "steps" not in ajustes:
        return
    for n in g.values():
        e = n.get("inputs", {})
        if "steps" in e and isinstance(e["steps"], int):
            e["steps"] = ajustes["steps"]
        if "cfg" in e and isinstance(e["cfg"], (int, float)):
            e["cfg"] = ajustes["cfg"]
        if "sampler_name" in e and isinstance(e["sampler_name"], str):
            e["sampler_name"] = ajustes["sampler"]


# ---- Modo rapido (EasyCache, no nativo do ComfyUI, 25/12/2026) ----------------
# Reaproveita o resultado de passos parecidos em vez de calcular todos. O valor e o
# reuse_threshold medido na 5070 Ti com 3 cenas por modelo a 1024x1024, mesma seed:
#   FLUX 3 base 26,6 -> 17,4 s | FLUX 2 Klein 32,3 -> 22,4 s | MOSS 11,9 -> 8,9 s.
# O Qwen Image 2.1 ficou FORA de proposito: ganhava 41%, mas borrava texto pequeno.
# So texto -> imagem: com referencias o grafo e outro e nao foi medido.
RAPIDO = {"flux3": 0.10, "klein": 0.10, "moss": 0.20}
# Video: so o MiniMax H3 em Quality (40 passos): 131 -> 90 s em 3 s a 864x480 (2 cenas).
# Nos destilados (LTX 2.5, H3 turbo e Pika, 6 a 8 passos) o EasyCache nao pula nada.
RAPIDO_H3 = 0.10
RAPIDO_H3_MODOS = ("texto", "imagem", "primeiro_ultimo")


def limiar_rapido(p) -> float | None:
    """O limiar do EasyCache para este pedido, ou None quando o modo rapido nao vale."""
    if not getattr(p, "modo_rapido", False):
        return None
    if p.modelo == "video":
        h3 = (p.modelo_video == "minimax" and not p.turbo and not p.estilo_h3
              and p.modo_video in RAPIDO_H3_MODOS)
        return RAPIDO_H3 if h3 else None
    if p.modelo not in RAPIDO or p.referencias or p.nativo_4k:
        return None
    if p.modelo == "flux3" and versao_flux3(p) == "rapida":
        return None  # a destilada ja pula passos por conta propria
    return RAPIDO[p.modelo]


def aplicar_rapido(g: dict, pedido) -> bool:
    """Poe o EasyCache entre o modelo (com LoRA, se houver) e quem amostra."""
    limiar = limiar_rapido(pedido)
    if limiar is None:
        return False
    alvos = [k for k, n in g.items() if n.get("class_type") in ("KSampler", "BasicGuider", "CFGGuider")]
    for k in alvos:
        g[f"rapido_{k}"] = {"class_type": "EasyCache", "inputs": {
            "model": g[k]["inputs"]["model"], "reuse_threshold": limiar,
            "start_percent": 0.15, "end_percent": 0.95, "verbose": False}}
        g[k]["inputs"]["model"] = [f"rapido_{k}", 0]
    return bool(alvos)


# ---- LTX 2.5 em GGUF (placas AMD e de 12 GB, 16/11/2026) --------------------
# O pacote padrao do LTX 2.5 usa arquivos int8 "convrot", feitos para placas NVIDIA:
# numa AMD (ZLUDA/ROCm) eles nao rodam. O pacote "ltx25_gguf" traz o mesmo modelo em
# GGUF (unsloth/LTX-2.5-GGUF, lido pelo no UnetLoaderGGUF da extensao ComfyUI-GGUF) e o
# Gemma completo em bf16 (que fica na RAM). Os grafos continuam pedindo os arquivos int8;
# aqui, quando o int8 NAO esta instalado e a versao GGUF esta, o grafo e trocado.
LTX25_INT8 = "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors"
LTX25_GEMMA_INT8 = "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors"
LTX25_GGUF_PREFIXO = "ltx-2.5-22b-distilled-"  # + quantizacao + .gguf
LTX25_GEMMA_BF16 = "gemma4-12b-with-proj-ltx-2.5-bf16.safetensors"
# Do mais leve que ainda fica bom ao mais pesado: com menos de 14 GB na placa, o primeiro
# que existir; com mais, o maior que existir.
LTX25_GGUF = ("Q4_K_M", "UD-Q4_K_XL", "Q3_K_M", "UD-Q3_K_XL", "Q5_K_M", "UD-Q5_K_XL",
              "Q6_K", "Q8_0", "Q2_K", "UD-Q2_K_XL")
_CACHE_LTX = {"quando": 0.0, "achados": None}


def _base(nome: str) -> str:
    return str(nome).replace("\\", "/").split("/")[-1]


def _procurar(pastas: tuple[str, ...], padrao: str) -> list[str]:
    """Nomes relativos (como o ComfyUI lista) dos arquivos `padrao` nestas pastas de modelos."""
    achados = []
    for pasta in pastas:
        raiz = pathlib.Path(config.MODELOS_DIR) / pasta
        if raiz.is_dir():
            achados += [str(p.relative_to(raiz)).replace("/", os.sep) for p in raiz.rglob(padrao)]
    return achados


def achar_ltx25() -> dict:
    """O que existe do LTX 2.5 neste PC: int8 (padrao), GGUF e Gemma bf16."""
    if _CACHE_LTX["achados"] is not None and time.time() - _CACHE_LTX["quando"] < 60:
        return _CACHE_LTX["achados"]
    ggufs = _procurar(("diffusion_models", "unet"), LTX25_GGUF_PREFIXO + "*.gguf")
    por_quant = {}
    for nome in ggufs:
        quant = _base(nome)[len(LTX25_GGUF_PREFIXO):-len(".gguf")]
        por_quant.setdefault(quant, nome)
    ordem = list(LTX25_GGUF) if preferir_leve() else list(reversed(LTX25_GGUF))
    escolhido = next((por_quant[q] for q in ordem if q in por_quant), None)
    if escolhido is None and ggufs:
        escolhido = ggufs[0]  # uma quantizacao que nao esta na lista: serve igual
    achados = {
        "int8": bool(_procurar(("diffusion_models", "unet"), LTX25_INT8)),
        "gemma_int8": bool(_procurar(("text_encoders", "clip"), LTX25_GEMMA_INT8)),
        "gguf": escolhido,
        "gemma_bf16": next(iter(_procurar(("text_encoders", "clip"), LTX25_GEMMA_BF16)), None),
    }
    _CACHE_LTX.update(quando=time.time(), achados=achados)
    return achados


def aplicar_ltx25_gguf(g: dict, achados: dict | None = None) -> bool:
    """Troca o LTX 2.5 int8 do grafo pela versao GGUF quando so ela esta instalada.
    Devolve True se trocou algo."""
    alvos_unet = [n for n in g.values() if n.get("class_type") == "UNETLoader"
                  and _base(n["inputs"].get("unet_name", "")) == LTX25_INT8]
    alvos_clip = [n for n in g.values() if n.get("class_type") in ("CLIPLoader", "DualCLIPLoader")
                  and any(_base(v) == LTX25_GEMMA_INT8 for v in n["inputs"].values() if isinstance(v, str))]
    if not alvos_unet and not alvos_clip:
        return False
    a = achados or achar_ltx25()
    trocou = False
    if alvos_unet and not a["int8"] and a["gguf"]:
        for n in alvos_unet:
            n["class_type"] = "UnetLoaderGGUF"
            n["inputs"] = {"unet_name": a["gguf"]}
        trocou = True
    if alvos_clip and not a["gemma_int8"] and a["gemma_bf16"]:
        for n in alvos_clip:
            for k, v in n["inputs"].items():
                if isinstance(v, str) and _base(v) == LTX25_GEMMA_INT8:
                    n["inputs"][k] = a["gemma_bf16"]
        trocou = True
    return trocou
