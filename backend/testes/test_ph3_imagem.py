"""p-h3-image (Pruna): grafos traduzidos dos templates oficiais image_p_h3_t2i e
image_p_h3_image_edit (ComfyUI 0.44+). Os nomes de entrada vem do codigo dos nos
(comfy_extras/nodes_minimax_h3.py e nodes_textgen.py)."""
import pytest

import presets
import workflows


def _tipos(g):
    return {v["class_type"] for v in g.values()}


def test_texto_para_imagem_liga_o_pipeline_do_template():
    g = workflows.gerar_simples("ph3image", "um gato", "", 7, 1344, 1008)
    assert _tipos(g) >= {"UNETLoader", "LoraLoaderModelOnly", "MiniMaxH3SigmaShift", "CLIPLoader",
                         "TextGenerateV2", "PH3ImageConditioning", "BasicGuider", "KSamplerSelect",
                         "RandomNoise", "ManualSigmas", "SamplerCustomAdvanced", "VAEDecode", "SaveImage"}
    # O modelo exige o shift em 1.0/1.0.
    assert g["shift"]["inputs"]["shift_video"] == 1.0 and g["shift"]["inputs"]["shift_audio"] == 1.0
    # Dois CLIPLoader do tipo minimax: o codificador e o prompt upsampler.
    clips = [v for v in g.values() if v["class_type"] == "CLIPLoader"]
    assert len(clips) == 2 and all(c["inputs"]["type"] == "minimax" for c in clips)
    # O conditioning le o TEXTO REESCRITO, nao o pedido cru.
    assert g["cond"]["inputs"]["prompt"] == ["texto", 0]
    assert g["texto"]["inputs"]["prompt"] == "Aspect ratio: 4:3\nRequest: um gato"
    assert g["amostra"]["inputs"]["latent_image"] == ["cond", 1]
    assert g["sigmas"]["inputs"]["sigmas"].count(",") == 8  # 8 passos = 9 sigmas
    assert g["ruido"]["inputs"]["noise_seed"] == 7
    assert not any(k.startswith("images.") for k in g["cond"]["inputs"])


@pytest.mark.parametrize("proporcao,esperado", [
    ("4:3", (3360, 2496)), ("3:2", (3552, 2368)), ("16:9", (3872, 2176)), ("1:1", (2912, 2912)),
    ("3:4", (2496, 3360)), ("9:16", (2176, 3872)),
])
def test_canvas_igual_ao_do_seletor_de_resolucao_do_template(proporcao, esperado):
    assert workflows._ph3_canvas(proporcao, 8.0) == esperado


def test_canvas_do_pedido_segue_a_proporcao_e_a_grade_de_32():
    g = workflows.gerar_simples("ph3image", "x", "", 1, 1920, 1080)
    c = g["cond"]["inputs"]
    assert (c["width"], c["height"]) == (3872, 2176)
    assert c["width"] % 32 == 0 and c["height"] % 32 == 0
    assert g["texto"]["inputs"]["prompt"].startswith("Aspect ratio: 16:9")


def test_texto_para_imagem_recusa_lote_e_referencia():
    with pytest.raises(ValueError):
        workflows.gerar_simples("ph3image", "x", "", 1, 1024, 1024, lote=2)
    with pytest.raises(ValueError):
        workflows.gerar_simples("ph3image", "x", "", 1, 1024, 1024, referencias=["a.png"])


def test_edicao_pequena_nao_e_reescalada():
    g = workflows.editar_ph3("change the lighting to night time", "a.png", (3360, 2496), 5)
    assert "escala" not in g
    c = g["cond"]["inputs"]
    assert c["images.image_1"] == ["ref", 0] and g["texto"]["inputs"]["images.image1"] == ["ref", 0]
    assert (c["width"], c["height"]) == (3360, 2496)
    assert g["texto"]["inputs"]["prompt"].startswith("Aspect ratio: 4:3\nRequest: change the lighting")


def test_edicao_acima_do_limite_e_reduzida_para_a_grade():
    g = workflows.editar_ph3("x", "a.png", (6000, 4000), 5)
    assert g["escala"]["class_type"] == "ImageScaleToTotalPixels"
    assert g["escala"]["inputs"]["megapixels"] == 8.0 and g["escala"]["inputs"]["resolution_steps"] == 32
    c = g["cond"]["inputs"]
    assert c["images.image_1"] == ["escala", 0] and g["texto"]["inputs"]["images.image1"] == ["escala", 0]
    assert c["width"] % 32 == 0 and c["height"] % 32 == 0
    assert c["width"] * c["height"] <= 8.0 * 1024 * 1024 * 1.02
    assert g["texto"]["inputs"]["prompt"].startswith("Aspect ratio: 3:2")


def test_lora_do_usuario_entra_logo_depois_do_unet():
    g = workflows.gerar_simples("ph3image", "x", "", 1, 1024, 1024)
    assert workflows.aplicar_lora_usuario(g, "minha.safetensors", 0.8)
    assert g["lora_usuario"]["inputs"]["model"] == ["unet", 0]
    assert g["lora_ph3"]["inputs"]["model"] == ["lora_usuario", 0]


def test_registro_nos_presets():
    assert presets.motor_do("ph3image") == presets.motor_do("ph3edit") == "ph3"
    assert {"ph3image", "ph3edit"} <= presets.MODELOS_MOTOR_FLUX3
    assert presets.EDICAO["ph3edit"]["max_referencias"] == 1
    assert presets.traduzir_referencias("troque @imagem1", "ph3edit") == "troque <Picture 1>"
    # Mesmos arquivos nos dois modos: um pacote so serve aos dois.
    for chave in ("unet", "lora", "clip", "upsampler", "vae"):
        assert presets.SIMPLE["ph3image"][chave] == presets.EDICAO["ph3edit"][chave]


def test_arquivos_do_grafo_estao_no_catalogo():
    import json
    pacotes = json.loads((presets.__file__ and __import__("pathlib").Path(presets.__file__).parent.parent
                          / "catalogo" / "pacotes.json").read_text(encoding="utf-8"))["pacotes"]
    p = next(x for x in pacotes if x["id"] == "ph3image")
    do_catalogo = {f"{a['subpasta']}/{a['arquivo']}" for a in p["arquivos"]}
    ficha = presets.SIMPLE["ph3image"]
    assert {ficha[k] for k in ("unet", "lora", "clip", "upsampler", "vae")} == do_catalogo
