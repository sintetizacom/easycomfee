"""MiniMax H3 Image na nuvem: o grafo tem de bater com o schema do no
MinimaxH3ImageNode (ComfyUI 0.46+): `size` e um DynamicCombo (2K/4K/custom)
com `size.aspect_ratio` dentro, e as referencias entram como `images.image_N`."""
import pytest

import presets
import workflows

IDS = ["minimaxh3img", "minimaxh3imghs"]


@pytest.mark.parametrize("modelo", IDS)
def test_ficha_do_modelo(modelo):
    ficha = presets.NUVEM[modelo]
    assert ficha["no"] == "MinimaxH3ImageNode"
    assert ficha["max_referencias"] == 16
    assert ficha["resolucoes"] == ["2K", "4K"]
    # "auto" deixaria o MiniMax escolher o formato sozinho.
    assert "auto" not in ficha["formato"][2]


def test_variantes_usam_o_modelo_certo():
    assert presets.NUVEM["minimaxh3img"]["campos"]["model"] == "MiniMax-H3-Image"
    assert presets.NUVEM["minimaxh3imghs"]["campos"]["model"] == "MiniMax-H3-Image-Highspeed"


def test_texto_para_imagem():
    g = workflows.gerar_api_generico(presets.NUVEM["minimaxh3img"], "um gato", 7, "16:9", "4K")
    ent = g["nuvem"]["inputs"]
    assert ent["size"] == "4K" and ent["size.aspect_ratio"] == "16:9"
    assert ent["prompt"] == "um gato" and ent["seed"] == 7
    assert not any(k.startswith("images") for k in ent)
    assert g["salva"]["inputs"]["images"] == ["nuvem", 0]


def test_nivel_1k_cai_no_primeiro_que_o_modelo_tem():
    g = workflows.gerar_api_generico(presets.NUVEM["minimaxh3imghs"], "x", 1, "9:16", "1K")
    assert g["nuvem"]["inputs"]["size"] == "2K"


def test_referencias_entram_como_autogrow():
    g = workflows.gerar_api_generico(presets.NUVEM["minimaxh3img"], "troque @Image1 por @Image2", 3,
                                     "1:1", "2K", ["a.png", "b.png"])
    ent = g["nuvem"]["inputs"]
    assert ent["images.image_1"] == ["img0", 0] and ent["images.image_2"] == ["img1", 0]


def test_mais_de_16_referencias_e_recusado():
    with pytest.raises(ValueError):
        workflows.gerar_api_generico(presets.NUVEM["minimaxh3img"], "x", 1, "1:1", "2K",
                                     [f"{i}.png" for i in range(17)])
