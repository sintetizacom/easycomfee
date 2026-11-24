"""Reiluminar: o LoRA mantem a esfera-guia (canto superior direito) no video final; o grafo
corta a faixa da direita onde ela fica."""
import pytest

import relight
import workflows


@pytest.mark.parametrize("largura", [512, 704, 832, 992, 1024, 1152, 1280])
def test_corte_fica_antes_do_cartao_e_na_grade_de_8(largura):
    lado, margem = relight._geometria(largura)
    corte = relight.largura_sem_esfera(largura)
    inicio_do_cartao = largura - lado - margem
    assert corte % 8 == 0
    assert 0 < corte <= inicio_do_cartao  # nada do cartao entra no resultado
    assert inicio_do_cartao - corte < 8   # e nao se perde mais do que a grade pede


def test_larguras_conhecidas():
    # 992 e 1024 sao os tamanhos que o app usa na aba Apps; 1280 e o do cartao do modelo.
    assert relight.largura_sem_esfera(992) == 864
    assert relight.largura_sem_esfera(1024) == 888
    assert relight.largura_sem_esfera(1280) == 1112


def test_grafo_corta_antes_de_montar_o_video():
    g = workflows.transformar_video("x.mp4", "LTX/2.3/lora.safetensors", "texto", 41, 992, 544,
                                    cortar_largura=864)
    c = g["sem_esfera"]
    assert c["class_type"] == "ImageCrop"
    assert c["inputs"] == {"image": ["decodifica", 0], "width": 864, "height": 544, "x": 0, "y": 0}
    assert g["video"]["inputs"]["images"] == ["sem_esfera", 0]


def test_sem_corte_o_grafo_e_o_de_sempre():
    g = workflows.transformar_video("x.mp4", "LTX/2.3/lora.safetensors", "texto", 41, 992, 544)
    assert "sem_esfera" not in g
    assert g["video"]["inputs"]["images"] == ["decodifica", 0]
