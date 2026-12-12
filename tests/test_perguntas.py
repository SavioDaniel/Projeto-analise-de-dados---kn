import pandas as pd

from src import perguntas, status_base
from test_volume_e_prazo import A, C, X, _notas
from test_risco import _base as _hist_base


def _ctx(extra_base=None):
    n = _notas({1: [("WMS", A, "OSASCO", 100, ""), ("CARREFOUR COM", C, "BARUERI", 50, "")], 2: [("TENDA", X, "CAMPINAS", 400, "")]})
    base = pd.DataFrame([("90", "retorno", "Retorno total", "NOTA VENCIDA", 300, "55", "ATACADAO BB", "Osasco", "WMS", 0, pd.Timestamp("2026-12-01"), "x"),
                         ("91", "retorno", "Retorno total", "SEM PEDIDO", 80, "56", "CARREFOUR BB", "Barueri", "C", 0, pd.Timestamp("2026-12-02"), "x"),
                         ("92", "entregue", "Entregue", None, 20, "56", "CARREFOUR BB", "Barueri", "C", 0, pd.Timestamp("2026-12-02"), "x")], columns=status_base.COLUNAS)
    status_base.atualizar(base, "b", pd.Timestamp("2026-12-05"))
    todas = status_base.aplicar(n)
    return perguntas.Contexto(todas, pd.DataFrame(columns=["Load", "situacao", "eta", "limite", "cliente", "cidade", "folga"]))


def test_maior_retorno_de_caixas_por_load():
    t, df = perguntas.maior_retorno_load(_ctx())
    assert "Load 55" in t and "300" in t and df.iloc[0]["Load"] == "55"


def test_rede_e_motivo_e_taxa():
    c = _ctx()
    assert "Atacadão" in perguntas.maior_retorno_rede(c)[0]
    assert "Nota Vencida" in perguntas.motivo_principal(c)[0]
    assert "380 de 400" in perguntas.taxa_retorno(c)[0]


def test_perguntas_sobre_pendentes_e_risco_nao_quebram():
    c = _ctx()
    for fn in (perguntas.mais_caixas_pendentes, perguntas.cidade_mais_pendente, perguntas.cliente_mais_caixas, perguntas.cargas_vermelhas,
               perguntas.situacao_entrega, perguntas.nao_cabe_no_horario, perguntas.cliente_que_mais_devolve, perguntas.maior_risco):
        texto, _ = fn(c)
        assert isinstance(texto, str) and texto
    assert "Load 2" in perguntas.mais_caixas_pendentes(c)[0]


def test_sem_base_pede_a_base():
    n = _notas({1: [("WMS", A, "OSASCO", 100, "")]})
    c = perguntas.Contexto(status_base.aplicar(n), pd.DataFrame())
    assert "base" in perguntas.maior_retorno_load(c)[0].lower()
    assert "base" in perguntas.taxa_retorno(c)[0].lower()


def test_texto_livre_encontra_a_pergunta_certa():
    for frase, rot in [("qual teve maior retorno de caixas", "Load com mais retorno"),
                       ("qual tem maior risco de não entregar tudo", "Carga com maior risco"),
                       ("qual rede devolveu mais", "Rede que mais devolve"),
                       ("quantas caixas faltam entregar", "Falta entregar quanto?")]:
        i = perguntas.achar(frase)
        assert i and perguntas.PERGUNTAS[i[0]][0] == rot, frase
