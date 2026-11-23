"""O ComfyUI valida o nome do modelo com diferenca de caixa; o Windows nao. Se a pasta do
disco e "minimax" e o catalogo diz "Minimax", o grafo tem de pedir "minimax"."""
import asyncio

import pacotes

ARQ = {"arquivo": "vae_teste.safetensors", "pasta": "vae", "subpasta": "Minimax", "tamanho": 10}
PACOTE = {"id": "x", "arquivos": [ARQ]}


def _mapa(monkeypatch, nomes):
    async def listar(pastas):
        return {"vae": nomes}
    monkeypatch.setattr(pacotes, "carregar", lambda: [PACOTE])
    monkeypatch.setattr(pacotes, "_listar_pastas_cruas", listar)
    monkeypatch.setitem(pacotes._MAPA, "quando", 0.0)
    return asyncio.run(pacotes.mapa_local())


def test_so_a_caixa_difere_pede_a_grafia_do_motor(monkeypatch):
    mapa = _mapa(monkeypatch, ["minimax\\vae_teste.safetensors"])
    assert mapa == {"minimax/vae_teste.safetensors": "minimax\\vae_teste.safetensors"}
    grafo = {"v": {"class_type": "VAELoader", "inputs": {"vae_name": "Minimax/vae_teste.safetensors"}}}
    pacotes._MAPA.update(quando=__import__("time").time(), mapa=mapa)
    assert asyncio.run(pacotes.ajustar_grafo(grafo))["v"]["inputs"]["vae_name"] == "minimax\\vae_teste.safetensors"


def test_nome_igual_nao_e_trocado(monkeypatch):
    assert _mapa(monkeypatch, ["Minimax\\vae_teste.safetensors"]) == {}
