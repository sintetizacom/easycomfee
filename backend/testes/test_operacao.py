# -*- coding: utf-8 -*-
"""Regressões de acesso local, custo e retomada. Não chama o ComfyUI."""

import asyncio
import json
import pathlib
import sys
import tempfile

import httpx
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import app as A  # noqa: E402
import biblioteca as B  # noqa: E402


async def acesso_local():
    transporte = httpx.ASGITransport(app=A.app)
    async with httpx.AsyncClient(transport=transporte,
                                 base_url="http://127.0.0.1:8600") as c:
        pedido = {"modelo": "krea", "prompt": ""}  # recusa antes da fila
        r = await c.post("/api/gerar", json=pedido,
                         headers={"Origin": "https://site-externo.example"})
        assert r.status_code == 403, r.text
        r = await c.post("/api/gerar", json=pedido,
                         headers={"Origin": "http://127.0.0.1:8600"})
        assert r.status_code == 400, r.text
        r = await c.post("/api/gerar", json=pedido,
                         headers={"Sec-Fetch-Site": "cross-site"})
        assert r.status_code == 403, r.text
        r = await c.post("/api/gerar", json=pedido,
                         headers={"Host": "site-externo.example"})
        assert r.status_code == 403, r.text
        # Abrir a pagina por um link de outro site (ChatGPT, 29/10/2026) e permitido;
        # a API chamada de outro site, mesmo como navegacao, continua recusada.
        link = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
        r = await c.get("/?utm_source=chatgpt.com", headers=link)
        assert r.status_code != 403, r.text
        r = await c.get("/api/tarefas", headers=link)
        assert r.status_code == 403, r.text
        r = await c.get("/", headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors"})
        assert r.status_code == 403, r.text
        r = await c.get("/", headers={**link, "Host": "site-externo.example"})
        assert r.status_code == 403, r.text
    cliente = TestClient(A.app, base_url="http://127.0.0.1:8600")
    try:
        with cliente.websocket_connect(
                "/ws", headers={"Host": "127.0.0.1:8600",
                                 "Origin": "https://site-externo.example"}):
            raise AssertionError("WebSocket externo foi aceito")
    except WebSocketDisconnect as e:
        assert e.code == 1008
    with cliente.websocket_connect(
            "/ws", headers={"Host": "127.0.0.1:8600",
                             "Origin": "http://127.0.0.1:8600"}):
        pass


async def persistencia_e_custo():
    antigo_banco, antigas_tarefas, antiga_fila = B.BANCO, A.TAREFAS, A.FILA
    antigas_funcoes = (A.comfy.esta_vivo, A.comfy.historico,
                       A.comfy.tamanho_imagem, A.comfy.dimensoes_imagem)
    try:
        with tempfile.TemporaryDirectory() as pasta:
            B.BANCO = pathlib.Path(pasta) / "teste.db"
            B.criar_tabelas()
            imagens = [json.dumps({"nome": f"saida-{n}.png", "subpasta": "teste"})
                       for n in (1, 2, 3)]
            with B._conectar() as con:
                for n in (1, 2, 3):
                    con.execute("""INSERT INTO imagens
                        (criada_em, modelo, prompt, prompt_final, arquivo,
                         subpasta, parametros) VALUES (0,'teste','','',?, 'teste','{}')""",
                                (f"saida-{n}.png",))
            assert B.anotar_custo(imagens, 0.1201) == 3
            assert B.gasto_total()["usd"] == 0.1201

            na_fila = A.Tarefa(A.PedidoGeracao(modelo="krea", prompt="teste"))
            incerta = A.Tarefa(A.PedidoGeracao(modelo="krea", prompt="teste"))
            incerta.estado = "submetendo"
            executando = A.Tarefa(A.PedidoGeracao(modelo="krea", prompt="teste"))
            executando.estado = "executando"
            executando.prompt_id = "prompt-recuperado"
            B.salvar_tarefa(na_fila.registro())
            B.salvar_tarefa(incerta.registro())
            B.salvar_tarefa(executando.registro())
            A.TAREFAS = {t.id: A.Tarefa.de_registro(t.registro())
                         for t in (na_fila, incerta, executando)}
            A.FILA = asyncio.Queue()

            async def vivo():
                return True

            consultas = 0

            async def historico(_):
                nonlocal consultas
                consultas += 1
                if consultas == 1:
                    # O ComfyUI pode deixar /history sem resposta enquanto um
                    # modelo pesado monopoliza a GPU. Isso deve ser polling
                    # transitório, não erro da geração.
                    raise httpx.ReadTimeout("", request=httpx.Request("GET", "http://motor/history"))
                return {"status": {"status_str": "success"},
                        "outputs": {"salva": {"images": [
                            {"filename": "recuperada.png", "subfolder": "teste",
                             "type": "output"}]}}}

            async def tamanho(*_):
                return 1234

            async def dimensoes(*_):
                return 256, 256

            A.comfy.esta_vivo = vivo
            A.comfy.historico = historico
            A.comfy.tamanho_imagem = tamanho
            A.comfy.dimensoes_imagem = dimensoes
            await A.recuperar_pendentes()
            assert A.FILA.qsize() == 1
            assert A.TAREFAS[incerta.id].estado == "erro"
            assert "histórico" in A.TAREFAS[incerta.id].erro
            assert A.TAREFAS[na_fila.id].estado == "na_fila"
            assert A.TAREFAS[executando.id].estado == "pronto"
            assert consultas == 2
            assert B.listar(limite=5)[0]["arquivo"] == "recuperada.png"
            assert len(B.carregar_tarefas()) == 3
    finally:
        B.BANCO, A.TAREFAS, A.FILA = antigo_banco, antigas_tarefas, antiga_fila
        (A.comfy.esta_vivo, A.comfy.historico,
         A.comfy.tamanho_imagem, A.comfy.dimensoes_imagem) = antigas_funcoes


async def cobranca_anterior_bloqueia_novo_envio_pago():
    antigo_enfileirar = A.comfy.enfileirar
    antigo_saldo = A.chaves.saldo
    antiga_cobranca = A.COBRANCA_PENDENTE
    antigo_banco = B.BANCO
    try:
        with tempfile.TemporaryDirectory() as pasta:
            B.BANCO = pathlib.Path(pasta) / "cobranca.db"
            B.criar_tabelas()
            chamados = []

            async def enfileirar(grafo):
                chamados.append(grafo)
                return "prompt-teste"

            async def saldo(forcar=False):
                return {"ok": True, "usd": 10.0}

            A.comfy.enfileirar = enfileirar
            A.chaves.saldo = saldo
            pendencia = asyncio.Event()
            A.COBRANCA_PENDENTE = asyncio.create_task(pendencia.wait())
            modelo_pago = next(iter(A.presets.NUVEM))
            tarefa = A.Tarefa(A.PedidoGeracao(modelo=modelo_pago, prompt="teste"))
            envio = asyncio.create_task(A.submeter(tarefa, {"teste": True}))
            await asyncio.sleep(0)
            assert not chamados, "enviou outra geração paga antes de apurar a anterior"
            pendencia.set()
            await envio
            assert len(chamados) == 1
            assert tarefa.saldo_antes == 10.0
            assert tarefa.estado == "executando"
    finally:
        A.comfy.enfileirar = antigo_enfileirar
        A.chaves.saldo = antigo_saldo
        A.COBRANCA_PENDENTE = antiga_cobranca
        B.BANCO = antigo_banco


async def main():
    await acesso_local()
    await persistencia_e_custo()
    await cobranca_anterior_bloqueia_novo_envio_pago()
    print("acesso local, divisão de custo e recuperação segura passaram")


if __name__ == "__main__":
    asyncio.run(main())


def test_interface_nao_sai_da_pasta():
    # A rota da interface nao pode entregar arquivos de fora de frontend/dist
    # (por exemplo backend/chaves.json) com "../" codificado.
    async def rodar():
        transporte = httpx.ASGITransport(app=A.app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://127.0.0.1:8600") as c:
            for caminho in ("/..%2f..%2fbackend%2fapp.py", "/%2e%2e/%2e%2e/backend/app.py",
                            "/..%5c..%5cbackend%5capp.py"):
                r = await c.get(caminho)
                assert "Servidor do Editor" not in r.text, caminho
    if A.ESTATICOS.exists():
        asyncio.run(rodar())


def test_rotas_get_nao_se_repetem():
    # Duas rotas GET com o mesmo endereco: so a primeira responde (o progresso dos
    # nos do Config Models ficou mudo assim, 27/10/2026).
    from collections import Counter
    rotas = Counter((r.path, m) for r in A.app.routes for m in getattr(r, "methods", ()) or ())
    assert not [k for k, n in rotas.items() if n > 1]


def teste_prompt_tem_limite_de_12000_caracteres():
    # Varredura de 29/10/2026: 30.000 caracteres passavam (e ganhavam preco).
    import pydantic
    import pytest
    assert len(A.PedidoGeracao(modelo="krea", prompt="x" * 12000).prompt) == 12000
    with pytest.raises(pydantic.ValidationError):
        A.PedidoGeracao(modelo="krea", prompt="x" * 12001)


def test_diretor_cortes_so_aceita_todas_as_tomadas():
    """Cinema, "One video with cuts": faltou tomada, volta vazio e a tela usa o texto simples."""
    import prompting as P
    assert P.separar_tomadas("SHOT 1: A wide shot shows a dog.\n\n**SHOT 2:** A close-up of\nthe same dog.", 2) == [
        "A wide shot shows a dog.", "A close-up of the same dog."]
    assert P.separar_tomadas("SHOT 1: A wide shot.", 2) == []
    assert P.separar_tomadas("SHOT 1: A.\nSHOT 2: B.\nSHOT 3: C.", 2) == []
    assert P.separar_tomadas("A paragraph with a shot 2: inside.", 2) == []


def test_diretor_cortes_recusa_texto_sem_o_elenco(monkeypatch):
    import asyncio
    import prompting as P

    async def executar(*_a, **_k):
        return {}

    async def texto_de(_s):
        return "SHOT 1: A wide shot shows a plane.\nSHOT 2: A close-up of the plane."
    monkeypatch.setattr(P.comfy, "executar", executar)
    monkeypatch.setattr(P.comfy, "texto_de", texto_de)
    planos = [("Wide shot", ""), ("Close-up", "")]
    assert asyncio.run(P.diretor_cortes("@image1 flies", planos, "")) == []
    assert len(asyncio.run(P.diretor_cortes("a plane flies", planos, ""))) == 2


def test_diretor_mantem_as_tags_das_imagens():
    """Cinema Studio, Director mode: o LLM nao ve as imagens e trocava "@image1" (um aviao)
    por "a lone figure"; o close-up saia uma pessoa. A tag perdida volta para o texto."""
    import prompting as P
    assert P._manter_tags("@image1 flies between towers", "A lone figure glides.") == \
        "@image1 from the reference image: A lone figure glides."
    assert P._manter_tags("@image1 meets @image2", "Two people talk.").startswith("@image1 and @image2 from the reference images:")
    assert P._manter_tags("@image1 flies", "@image1 glides low.") == "@image1 glides low."
    assert P._manter_tags("a plane flies", "A plane glides.") == "A plane glides."


def test_decode_ltx_cabe_na_placa():
    """Video longo do LTX 2.5: o ladrilho de 512 nao cabia em 16 GB e a etapa final levava de 3 a 10 min."""
    import workflows as W

    def ladrilho(segundos, vram):
        g = W.gerar_video_ltx("x", 1, 1280, 704, segundos)
        dec = W.ajustar_decode_ltx(g, vram)["decodifica"]["inputs"]
        assert (dec["temporal_size"], dec["overlap"]) == (4096, 64)
        return dec["tile_size"]
    assert [ladrilho(s, 15.9) for s in (5, 7, 10, 15)] == [512, 512, 448, 320]
    assert ladrilho(15, 31.8) == 512 and ladrilho(10, 8) == 256
    assert ladrilho(10, None) == 512
    # As referencias ja decodificam em pedacos curtos: ficam como estao.
    g = W.gerar_video_ltx_msr("x", 1, ["a.png"], largura=1280, altura=704, duracao=10)
    assert W.ajustar_decode_ltx(g, 15.9)["decodifica"]["inputs"]["tile_size"] == 512


def _desligar_simulado(monkeypatch, fechou):
    """Chama /api/desligar sem fechar nada de verdade; devolve a resposta e o que o vigia faria."""
    import motores
    pausa_ao_fechar = []

    async def fora_do_ar(self, *a, **k):
        raise httpx.ConnectError("x")

    class Laco:
        def call_later(self, *a):
            pass
    monkeypatch.setattr(A, "_geracao_em_andamento", lambda: False)
    monkeypatch.setattr(httpx.AsyncClient, "get", fora_do_ar)
    monkeypatch.setattr(motores, "GERENCIADO", True)
    monkeypatch.setattr(motores, "desligar", lambda: pausa_ao_fechar.append(motores._pausa.is_set()) or fechou)
    monkeypatch.setattr(motores, "desligar_segundo", lambda porta: None)
    monkeypatch.setattr(motores, "_limpar", lambda: {"acao": "relancou"})

    async def rodar():
        real = asyncio.get_running_loop
        monkeypatch.setattr(A.asyncio, "to_thread", _direto)
        monkeypatch.setattr(A.asyncio, "get_running_loop", lambda: Laco())
        try:
            return await A.desligar()
        finally:
            monkeypatch.setattr(A.asyncio, "get_running_loop", real)
    try:
        return asyncio.run(rodar()), pausa_ao_fechar, motores.limpar()["acao"]
    finally:
        motores._pausa.clear()


async def _direto(f, *a):
    return f(*a)


def test_desligar_pausa_o_vigia(monkeypatch):
    """O vigia religava o ComfyUI entre fechar o motor e o app sair."""
    r, pausa, vigia = _desligar_simulado(monkeypatch, True)
    assert pausa == [True] and vigia == "nada"
    assert r["motores_fechados"] and not r["motor_aberto"]


def test_desligar_avisa_quando_o_motor_fica_aberto(monkeypatch):
    r, _, _ = _desligar_simulado(monkeypatch, False)
    assert not r["motores_fechados"] and r["motor_aberto"]
