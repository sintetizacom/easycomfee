"""MiniMax Music 3: o idioma e a voz entram no prompt (sem isso ele nao canta a letra em portugues)."""
from types import SimpleNamespace

import musica


def _p(**kw):
    base = dict(modelo_musica="minimax-music3", prompt="MPB ballad", vocal_musica=True, idioma_musica="pt",
                genero_vocal_musica="feminino", encerramento_musica="original", referencia_musica=None,
                duracao_musica=45, margem_musica=10)
    base.update(kw)
    return SimpleNamespace(**base)


def test_portugues_e_voz_feminina_vao_no_prompt():
    d, _ = musica.configuracao_geracao(_p())
    assert d.startswith("MPB ballad\n")
    assert "Female vocalist singing in Brazilian Portuguese" in d


def test_voz_livre_nao_cita_genero():
    d, _ = musica.configuracao_geracao(_p(genero_vocal_musica="livre", idioma_musica="en"))
    assert "Vocalist singing in English" in d and "emale" not in d.replace("Female", "")


def test_instrumental_fica_sem_dica():
    d, _ = musica.configuracao_geracao(_p(vocal_musica=False))
    assert "singing" not in d


def test_outros_modelos_nao_mudam():
    d, _ = musica.configuracao_geracao(_p(modelo_musica="stable-audio3"))
    assert "singing" not in d


def test_ace_step_ganha_idioma_e_voz_sem_a_frase_do_comeco():
    d, _ = musica.configuracao_geracao(_p(modelo_musica="ace-step15"))
    assert "Female lead vocal." in d
    assert d.endswith("Female vocalist singing in Brazilian Portuguese, clear intelligible lyrics.")
    assert "right at the beginning" not in d


def test_ace_step_instrumental_fica_sem_dica():
    d, _ = musica.configuracao_geracao(_p(modelo_musica="ace-step15", vocal_musica=False))
    assert "singing" not in d
