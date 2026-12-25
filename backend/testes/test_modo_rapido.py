"""Modo rapido (EasyCache): so nos modelos medidos, e por cima da LoRA."""
import pytest

import variantes as v
import workflows as W


class P:
    def __init__(self, modelo, **k):
        self.modelo, self.modo_rapido, self.referencias = modelo, True, []
        self.nativo_4k, self.variante = False, ""
        self.__dict__.update(k)


@pytest.fixture(autouse=True)
def _flux3(monkeypatch):
    monkeypatch.setattr(v, "achar_flux3", lambda: {"base": "a.safetensors", "rapida": "b.safetensors"})


@pytest.mark.parametrize("modelo,limiar", [("flux3", 0.10), ("klein", 0.10), ("moss", 0.20)])
def test_entra_entre_o_modelo_e_o_sampler(modelo, limiar):
    g = W.gerar_simples(modelo, "x", "", 1, 1024, 1024)
    antes = g["amostra"]["inputs"]["model"]
    assert v.aplicar_rapido(g, P(modelo))
    no = g[g["amostra"]["inputs"]["model"][0]]
    assert no["class_type"] == "EasyCache" and no["inputs"]["reuse_threshold"] == limiar
    assert no["inputs"]["model"] == antes


def test_fica_depois_da_lora():
    g = W.gerar_simples("klein", "x", "", 1, 1024, 1024)
    W.aplicar_lora_usuario(g, "a.safetensors", 1.0)
    v.aplicar_rapido(g, P("klein"))
    assert g["rapido_amostra"]["inputs"]["model"] == ["lora_usuario", 0]


def _video(**k):
    return P("video", **{"modelo_video": "minimax", "turbo": False, "estilo_h3": "", "modo_video": "texto", **k})


def test_h3_quality_entra_so_no_guia():
    g = W.gerar_video_minimax("x", 1, 864, 480, 3, turbo=False)
    assert v.aplicar_rapido(g, _video())
    assert g[g["guia"]["inputs"]["model"][0]]["class_type"] == "EasyCache"
    assert g["sigmas"]["inputs"]["model"] == ["unet", 0]


@pytest.mark.parametrize("k", [{"turbo": True}, {"estilo_h3": "pika"}, {"modo_video": "referencia"},
                               {"modo_video": "pose"}, {"modelo_video": "ltx"}])
def test_video_sem_passos_a_pular_fica_igual(k):
    assert v.limiar_rapido(_video(**k)) is None


@pytest.mark.parametrize("p", [
    P("flux3", modo_rapido=False), P("qwen21"), P("krea"), P("flux3", referencias=["a.png"]),
    P("flux3", nativo_4k=True), P("flux3", variante="rapida")])
def test_nao_mexe_no_grafo(p):
    g = W.gerar_simples(p.modelo, "x", "", 1, 1024, 1024)
    assert not v.aplicar_rapido(g, p)
    assert all(n["class_type"] != "EasyCache" for n in g.values())
