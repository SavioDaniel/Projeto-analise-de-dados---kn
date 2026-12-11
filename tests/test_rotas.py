import tempfile
from pathlib import Path

import pandas as pd

from src import config, rotas


def test_trocar_a_ordem_de_entrega():
    ids = ["a", "b", "c"]
    assert rotas.nova_ordem(ids, {2: 1}) == ["c", "a", "b"]      # última vira a primeira
    assert rotas.nova_ordem(ids, {0: 3}) == ["b", "c", "a"]      # primeira vira a última
    assert rotas.nova_ordem(ids, {}) == ids


def test_ordem_fica_salva_e_pode_voltar_ao_padrao():
    antigo = config.ARQ_ORDENS
    with tempfile.TemporaryDirectory() as d:
        config.ARQ_ORDENS = Path(d) / "o.json"
        try:
            assert rotas.carregar_ordem("f|1") is None
            rotas.salvar_ordem("f|1", ["x", "y"])
            assert rotas.carregar_ordem("f|1") == ["x", "y"]
            rotas.apagar_ordem("f|1")
            assert rotas.carregar_ordem("f|1") is None
        finally:
            config.ARQ_ORDENS = antigo


def test_tempo_acumulado_muda_com_a_ordem():
    p = pd.DataFrame([
        dict(parada="perto", cliente="P", loja="", cidade_nome="Osasco", rede="", notas=1, lat=-23.53, lon=-46.79),
        dict(parada="longe", cliente="L", loja="", cidade_nome="Campinas", rede="", notas=1, lat=-22.91, lon=-47.06),
        dict(parada="perto2", cliente="P2", loja="", cidade_nome="Osasco", rede="", notas=1, lat=-23.53, lon=-46.79)])
    org = ("São Paulo", -23.55, -46.63)
    a = rotas.montar(org, rotas.aplicar_ordem(p, ["perto", "perto2", "longe"]), False, 30)
    b = rotas.montar(org, rotas.aplicar_ordem(p, ["longe", "perto", "perto2"]), False, 30)
    assert list(a["tabela"]["parada"]) == ["perto", "perto2", "longe"]
    assert a["tabela"]["chegada_min"].is_monotonic_increasing
    assert a["chegada_ultima_min"] != b["chegada_ultima_min"]
    assert a["tabela"].loc[1, "trecho_min"] == config.MIN_MESMA_CIDADE   # duas lojas na mesma cidade


def test_rota_passa_por_todas_as_entregas_e_muda_quando_a_ordem_muda():
    """Três lojas na MESMA cidade (endereços diferentes): a linha tem que ir de uma à outra, na ordem escolhida."""
    p = pd.DataFrame([
        dict(parada="a", cliente="A", loja="", endereco="", cidade_nome="Guarulhos", rede="", notas=1, lat=-23.440, lon=-46.560, precisao="endereço"),
        dict(parada="b", cliente="B", loja="", endereco="", cidade_nome="Guarulhos", rede="", notas=1, lat=-23.480, lon=-46.500, precisao="endereço"),
        dict(parada="c", cliente="C", loja="", endereco="", cidade_nome="Guarulhos", rede="", notas=1, lat=-23.430, lon=-46.470, precisao="endereço")])
    org = ("São Paulo", -23.55, -46.63)

    def pontos(ordem):
        return rotas.montar(org, rotas.aplicar_ordem(p, ordem), False, 30)["linha"]
    abc, cab = pontos(["a", "b", "c"]), pontos(["c", "a", "b"])
    assert abc[0] == (org[2], org[1]) and abc[-1] == (-46.470, -23.430)       # começa na saída, termina na última entrega
    assert abc[1:] == [(-46.560, -23.440), (-46.500, -23.480), (-46.470, -23.430)]   # passa por todas, na ordem
    assert cab[1:] == [(-46.470, -23.430), (-46.560, -23.440), (-46.500, -23.480)] and abc != cab


def test_saida_da_entrega_soma_o_tempo_parado():
    p = pd.DataFrame([dict(parada="a", cliente="A", loja="", endereco="", cidade_nome="Osasco", rede="", notas=1,
                           lat=-23.53, lon=-46.79, precisao="endereço")])
    t = rotas.montar(("São Paulo", -23.55, -46.63), p, False, 30)["tabela"].iloc[0]
    assert round(t["chegada_min"] + 30) == round(rotas.montar(("São Paulo", -23.55, -46.63), p, False, 0)["tabela"].iloc[0]["chegada_min"] + 30)
    assert t["saida"] != t["tempo"]
