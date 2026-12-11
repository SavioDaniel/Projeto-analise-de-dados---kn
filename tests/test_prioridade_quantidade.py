import pandas as pd

from src import prioridade, redes, tempo
from test_volume_e_prazo import A, X, _notas


def test_hhmm_aceita_vazio_e_nan():
    """Cliente sem horário de recebimento chega como NaN do pandas: isso derrubava o cartão dos Críticos."""
    assert tempo.hhmm(float("nan")) == "-" and tempo.hhmm(None) == "-" and tempo.hhmm(pd.NA) == "-"
    assert tempo.hhmm(630) == "10:30" and tempo.hhmm(630.4) == "10:30"


def test_cliente_com_mais_caixas_aparece_mesmo_sem_ser_atacadao_ou_carrefour():
    n = _notas({1: [("WMS SUPERMERCADOS", A, "A", 20, ""), ("PAGUE MENOS COMERCIO", "PAGUE MENOS", "B", 30, ""),
                    ("HIGA PRODUTOS ALIMENTICIOS", "ATC SPIII", "C", 1539, "")]})
    r = redes.avaliar_cargas(n).iloc[0]
    assert r["prio_cliente"].startswith("HIGA") and r["prio_qtd"] == 1539 and r["prio_pct"] == 97
    assert "HIGA" in r["prio_texto"] and "1.539 cx" in r["prio_texto"]
    assert "sem horário de recebimento cadastrado" in r["prio_texto"]                  # Higa não tem limite: não compara horários
    assert "fecha o recebimento antes" not in r["prio_texto"]
    assert r["pref_rede"] == ""                                                       # Atacadão tem só 20 cx: sem preferência


def test_avisa_quando_outro_cliente_fecha_antes_do_prioritario():
    n = _notas({1: [("DAVO SUPERMERCADOS", "DAVO", "A", 500, ""), ("TENDA", X, "B", 10, "Recebimento até as 09:00")]})
    t = redes.avaliar_cargas(n).iloc[0]["prio_texto"]
    assert "DAVO" in t and "fecha o recebimento antes" in t and "09:00" in t


def test_carga_de_um_cliente_so_nao_tem_texto_de_prioridade():
    r = redes.avaliar_cargas(_notas({1: [("DAVO SUPERMERCADOS", "DAVO", "A", 500, "")]})).iloc[0]
    assert r["prio_texto"] == "" and r["prio_cliente"].startswith("DAVO")


def test_rankings_de_cargas_e_de_clientes():
    n = _notas({1: [("HIGA", "ATC SPIII", "A", 900, ""), ("DAVO", "DAVO", "B", 100, "")],
                2: [("WMS", A, "A", 300, ""), ("DAVO", "DAVO", "B", 50, "")],
                3: [("TENDA", X, "A", 10, "")]})
    av, p = redes.avaliar_cargas(n), redes.paradas(n)
    rc = prioridade.ranking_cargas(av)
    assert list(rc["Load"]) == ["1", "2", "3"] and list(rc["Posição"]) == [1, 2, 3]
    assert rc.iloc[0]["Cliente com mais caixas"] == "HIGA" and rc.iloc[0]["% da carga"] == 90
    cl = prioridade.ranking_clientes(p)
    assert list(cl["Cliente"][:2]) == ["HIGA", "WMS"] and cl.set_index("Cliente").at["DAVO", "Caixas"] == 150
    assert cl.set_index("Cliente").at["DAVO", "Cargas"] == 2
    assert prioridade.ranking_clientes(p, [3]).iloc[0]["Cliente"] == "TENDA"
    assert prioridade.ranking_clientes(p, []).empty


def test_pagina_dos_criticos_abre_com_cliente_sem_limite_de_recebimento():
    """Regressão: ValueError 'cannot convert float NaN to integer' no cartão da carga."""
    from streamlit.testing.v1 import AppTest

    def app():
        import sys
        sys.path.insert(0, "")
        from src import pag_criticos
        from test_volume_e_prazo import _notas as nt
        n = nt({1: [("HIGA PRODUTOS ALIMENTICIOS", "ATC SPIII", "CAMPINAS", 1539, ""), ("PAGUE MENOS COMERCIO", "PAGUE MENOS", "SAO PAULO", 30, "")],
                2: [("WMS SUPERMERCADOS", "ATACADAO BB", "OSASCO", 200, ""), ("CARREFOUR COM", "CARREFOUR BB", "BARUERI", 100, "")]})
        pag_criticos.pagina(n, "teste.xlsx")

    at = AppTest.from_function(app, default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
