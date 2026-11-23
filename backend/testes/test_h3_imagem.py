"""MiniMax H3 Image (modelo aberto, ComfyUI 0.46+): grafos traduzidos dos templates oficiais
image_minimax_h3_image_t2i e image_minimax_h3_image_edit."""
import json
import pathlib

import pytest

import presets
import workflows


def test_texto_para_imagem_nao_usa_o_llm():
    g = workflows.gerar_simples("h3image", "a red panda", "", 7, 1024, 1024)
    assert {v["class_type"] for v in g.values()} >= {
        "UNETLoader", "CLIPLoader", "VAELoader", "MiniMaxH3ImageConditioning",
        "ConditioningZeroOut", "KSampler", "VAEDecode", "SaveImage"}
    assert "texto" not in g and "molde" not in g  # o template deixa a reescrita desligada
    c = g["cond"]["inputs"]
    assert c["prompt"] == "a red panda"
    # 4 MP em 1:1 = 2048x2048 (o tamanho em que o modelo foi ajustado).
    assert (c["width"], c["height"]) == (2048, 2048)
    k = g["amostra"]["inputs"]
    assert (k["steps"], k["cfg"], k["sampler_name"], k["scheduler"], k["denoise"]) == (6, 1.0, "euler", "simple", 1.0)
    assert k["negative"] == ["neg", 0] and g["neg"]["inputs"]["conditioning"] == ["cond", 0]
    assert k["latent_image"] == ["cond", 1]


def test_canvas_segue_a_proporcao_na_grade_de_32():
    g = workflows.gerar_simples("h3image", "x", "", 1, 1920, 1080)
    c = g["cond"]["inputs"]
    assert c["width"] % 32 == 0 and c["height"] % 32 == 0
    assert abs(c["width"] / c["height"] - 16 / 9) < 0.03
    assert abs(c["width"] * c["height"] / (4 * 1024 * 1024) - 1) < 0.03


def test_texto_para_imagem_recusa_lote_e_referencia():
    with pytest.raises(ValueError):
        workflows.gerar_simples("h3image", "x", "", 1, 1024, 1024, lote=2)
    with pytest.raises(ValueError):
        workflows.gerar_simples("h3image", "x", "", 1, 1024, 1024, referencias=["a.png"])


def test_edicao_usa_o_llm_e_a_forma_da_imagem():
    g = workflows.editar_h3image("replace the taxi in <Picture 1>", ["a.png"], 5)
    # A imagem 1 vai a 4 MP e depois a multiplo de 32.
    assert g["esc_mp"]["inputs"]["resize_type"] == "scale total pixels"
    assert g["esc_mp"]["inputs"]["resize_type.megapixels"] == 4.0
    assert g["esc_m"]["inputs"]["input"] == ["esc_mp", 0]
    assert g["esc_m"]["inputs"]["resize_type"] == "scale to multiple"
    assert g["esc_m"]["inputs"]["resize_type.multiple"] == 32
    c = g["cond"]["inputs"]
    assert c["images.image_1"] == ["esc_m", 0]
    assert c["width"] == ["medida", 0] and c["height"] == ["medida", 1]
    assert g["medida"]["inputs"]["image"] == ["esc_m", 0]
    # O LLM le a imagem e a instrucao; a legenda expandida vira o prompt.
    t = g["texto"]["inputs"]
    assert t["images.image1"] == ["esc_m", 0] and t["prompt"] == ["molde", 0]
    assert t["sampling_mode"] == "on" and t["sampling_mode.top_k"] == 20 and t["sampling_mode.seed"] == 5
    assert g["molde"]["inputs"]["replace"] == "replace the taxi in <Picture 1>"
    assert g["molde"]["inputs"]["find"] == "{input text}" and "{input text}" in g["molde"]["inputs"]["string"]
    assert g["legenda"]["inputs"] == {"json_string": ["texto", 0], "key": "expanded_caption"}
    assert c["prompt"] == ["legenda", 0]
    llm = g["clip_llm"]["inputs"]
    assert llm["type"] == "minimax" and llm["clip_name"].endswith("qwen3.5_9b_w4a8_gptq.safetensors")


def test_edicao_com_referencias_liga_todas_nos_dois_nos():
    g = workflows.editar_h3image("x", ["a.png", "b.png", "c.png"], 1)
    c, t = g["cond"]["inputs"], g["texto"]["inputs"]
    assert c["images.image_1"] == ["esc_m", 0] and c["images.image_2"] == ["ref1", 0] and c["images.image_3"] == ["ref2", 0]
    # No TextGenerateV2 o nome e image1.., no Conditioning e image_1.. (as duas grafias do ComfyUI).
    assert t["images.image1"] == ["esc_m", 0] and t["images.image2"] == ["ref1", 0] and t["images.image3"] == ["ref2", 0]


def test_prompts_do_llm_sao_os_do_template():
    sistema = workflows._prompt_h3image("edicao_sistema.txt")
    assert "expanded_caption" in sistema and "\r" not in sistema
    assert workflows._prompt_h3image("edicao_molde.txt").count("{input text}") == 1


def test_lora_do_usuario_entra_depois_do_unet():
    g = workflows.gerar_simples("h3image", "x", "", 1, 1024, 1024)
    assert workflows.aplicar_lora_usuario(g, "minha.safetensors", 0.8)
    assert g["amostra"]["inputs"]["model"] == ["lora_usuario", 0]


def test_registro_nos_presets_e_motor():
    assert presets.motor_do("h3image") == presets.motor_do("h3imageedit") == "h3image"
    assert {"h3image", "h3imageedit"} <= presets.MODELOS_MOTOR_FLUX3
    assert presets.EDICAO["h3imageedit"]["max_referencias"] == 3
    assert presets.traduzir_referencias("troque @imagem2", "h3imageedit") == "troque <Picture 2>"


def test_arquivos_do_grafo_estao_no_catalogo():
    pacotes = json.loads((pathlib.Path(presets.__file__).parent.parent / "catalogo" / "pacotes.json")
                         .read_text(encoding="utf-8"))["pacotes"]
    p = next(x for x in pacotes if x["id"] == "minimax_h3_image")
    do_catalogo = {f"{a['subpasta']}/{a['arquivo']}" for a in p["arquivos"]}
    ficha = presets.SIMPLE["h3image"]
    assert {ficha[k] for k in ("unet", "clip", "llm", "vae")} == do_catalogo
    edit = presets.EDICAO["h3imageedit"]
    assert {edit[k] for k in ("unet", "clip", "llm", "vae")} == do_catalogo
