import pandas as pd

from src import risco, status_base


def _base(linhas):
    return pd.DataFrame([(str(i), cat, cat, oc, 10, "1", cl, cid, cli, 0, pd.Timestamp("2026-12-01"), "x")
                         for i, (cli, cl, cid, cat, oc) in enumerate(linhas)], columns=status_base.COLUNAS)


def _paradas(*itens):
    return pd.DataFrame([dict(Load=l, cliente=c, cluster=k, cidade=d, volume=v) for l, c, k, d, v in itens])


def _hist():
    ruim = [("CLIENTE RUIM LTDA", "ATACADAO BB", "OSASCO", "retorno", "NOTA VENCIDA")] * 16 + [("CLIENTE RUIM LTDA", "ATACADAO BB", "OSASCO", "entregue", None)] * 4
    bom = [("CLIENTE BOM SA", "DAVO", "BARUERI", "entregue", None)] * 20
    return risco.Historico(_base(ruim + bom))


def test_cliente_com_historico_ruim_pontua_mais_que_o_bom():
    h = _hist()
    r = risco.prever(_paradas((1, "Cliente Ruim Ltda.", "ATACADAO BB", "Osasco", 100), (2, "Cliente Bom S/A", "DAVO", "Barueri", 100)), h).set_index("Load")
    assert r.at[1, "prev_pct"] > 2 * r.at[2, "prev_pct"]
    assert r.at[1, "prev_nivel"] == 2 and r.at[2, "prev_nivel"] == 0
    assert "NOTA VENCIDA".title() in r.at[1, "prev_txt"] and "16" not in r.at[2, "prev_txt"]
    assert r.at[1, "prev_cobertura"] == 100


def test_pouco_historico_e_suavizado_e_cliente_novo_herda_o_cluster():
    h = risco.Historico(_base([("UNICA NOTA", "X", "Y", "retorno", "SEM PEDIDO")] + [("OUTRO", "X", "Y", "entregue", None)] * 30))
    unico = h.parada("Unica Nota", "X", "Y")["p"]
    assert unico < 0.5                                   # 1 nota ruim não vira 100%
    novo = h.parada("Cliente Que Nunca Apareceu", "X", "Y")
    assert novo["conhecido"] is False and novo["p"] > 0


def test_carga_pondera_por_caixas():
    h = _hist()
    peq = risco.prever(_paradas((1, "Cliente Ruim Ltda", "ATACADAO BB", "Osasco", 1), (1, "Cliente Bom SA", "DAVO", "Barueri", 999)), h).iloc[0]
    gde = risco.prever(_paradas((1, "Cliente Ruim Ltda", "ATACADAO BB", "Osasco", 999), (1, "Cliente Bom SA", "DAVO", "Barueri", 1)), h).iloc[0]
    assert gde["prev_pct"] > peq["prev_pct"] and gde["prev_cx"] > peq["prev_cx"]


def test_sem_historico_nao_inventa_risco():
    h = risco.Historico(_base([]))
    assert h.vazio and risco.prever(_paradas((1, "A", "B", "C", 5)), h).empty


def test_notas_nao_finalizadas_nao_entram_no_historico():
    b = _base([("A", "X", "Y", "transito", None)] * 10 + [("A", "X", "Y", "entregue", None)] * 10)
    assert risco.Historico(b).n_notas == 10


def test_padroes_so_clientes_com_minimo_de_notas():
    h = _base([("RUIM", "X", "Y", "retorno", "SEM PEDIDO")] * 8 + [("POUCO", "X", "Y", "retorno", "SEM PEDIDO")] * 2)
    g = risco.padroes(h)
    assert list(g["cliente"]) == ["RUIM"] and g.at[0, "taxa"] == 100
