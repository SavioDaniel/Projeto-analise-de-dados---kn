import pandas as pd
import pytest

from src import analise, config, pag_entrega, pag_retornos, redes, status_base
from test_volume_e_prazo import A, C, X, _notas

CAB = ["Data", "NF", "Status", "Ocorrência", "Load", "Cluster", "Local", "Nome do Recebedor", "Volumes Cxs", "Soma de Valor Total"]


def _xlsx(tmp_path, abas, nome="base.xlsx"):
    p = tmp_path / nome
    with pd.ExcelWriter(p) as w:
        pd.DataFrame({"x": ["ESTÁ TUDO CERTO COM O FINAL DA BASE"]}).to_excel(w, sheet_name="Painel", index=False)
        for aba, linhas in abas.items():
            pd.DataFrame(linhas, columns=CAB).to_excel(w, sheet_name=aba, index=False)
    return p


def test_categorias_do_status():
    c = status_base.categoria
    assert c("ENTREGUE") == "entregue" and c("ENTREGUE PARCIAL") == "parcial" and c("RETIRADO") == "retirado"
    assert c("RETORNO TOTAL") == "retorno" and c("REENTREGA") == "reentrega" and c("EM TRÂNSITO") == "transito"
    assert c("AG. EXPEDIÇÃO") == "pendente" and c(None) is None and c(float("nan")) is None


def test_le_todas_as_abas_ignora_painel_e_vale_a_data_mais_nova(tmp_path):
    p = _xlsx(tmp_path, {
        "Acompanhamento": [["2026-10-16", 100, "EM TRÂNSITO", None, "7", "ATACADAO BB", "Osasco", "WMS", 50, 1000.0],
                           ["2026-10-19", 101, "ENTREGUE", None, "7", "ATACADAO BB", "Osasco", "WMS", 70, 500.0]],
        "Final": [["2026-10-20", 100, "ENTREGUE", None, "7", "ATACADAO BB", "Osasco", "WMS", 50, 1000.0],
                  ["2026-10-20", 102, "RETORNO TOTAL", "NOTA VENCIDA ", "8", "CARREFOUR BB", "Barueri", "CARREFOUR", 30, 10.0]]})
    b = status_base.ler(p.read_bytes(), p.name).set_index("NF")
    assert set(b.index) == {"100", "101", "102"}                      # NF 100 aparece nas duas abas: uma linha só
    assert b.at["100", "categoria"] == "entregue"                     # a de data 20/10 vale mais que a de 16/10
    assert b.at["102", "ocorrencia"] == "NOTA VENCIDA" and b.at["102", "caixas"] == 30


def test_nf_em_formatos_diferentes_casa():
    assert status_base._nf(123.0) == "123" and status_base._nf("000123") == "123" and status_base._nf(" 123 ") == "123"
    assert status_base._nf(None) == "" and status_base._nf(float("nan")) == ""


def test_base_sem_nf_e_status_da_erro_claro(tmp_path):
    p = tmp_path / "x.xlsx"
    pd.DataFrame({"a": [1]}).to_excel(p, index=False)
    with pytest.raises(ValueError, match="NF e Status"):
        status_base.ler(p.read_bytes(), "x.xlsx")


def _base(*linhas):
    return pd.DataFrame(linhas, columns=["NF", "categoria", "status", "ocorrencia", "caixas", "load", "cluster", "cidade", "recebedor", "valor", "data", "aba"])


def test_carga_toda_entregue_sai_dos_criticos_e_a_parcial_e_reavaliada():
    n = _notas({1: [("WMS", A, "A", 100, ""), ("CARREFOUR COM", C, "B", 100, "")],        # 2 redes: crítica
                2: [("WMS", A, "A", 100, ""), ("CARREFOUR COM", C, "B", 100, ""), ("TENDA", X, "C", 10, "")]})   # NFs 1,2 / 3,4,5
    base = _base(*[(str(nf), "entregue", "Entregue", None, 1, "", "", "", "", 0, None, "x") for nf in (1, 2)],
                 (3, "retorno", "Retorno total", "SEM PEDIDO", 100, "", "", "", "", 0, None, "x"))
    base["NF"] = base["NF"].astype(str)
    antes = redes.avaliar_cargas(n).set_index("Load")
    assert antes.at[1, "nivel"] >= 1
    m = status_base.aplicar(n, base)
    pend = status_base.pendentes(m)
    assert set(pend["Load"]) == {2}                                   # a load 1 foi inteira entregue: some
    assert set(pend["NF"]) == {4, 5}                                  # na load 2 só sobraram as notas ainda pendentes
    depois = redes.avaliar_cargas(pend).set_index("Load")
    assert list(depois.index) == [2] and depois.at[2, "entregas"] == 2


def test_nota_fora_da_base_continua_pendente():
    n = _notas({1: [("WMS", A, "A", 100, "")]})
    m = status_base.aplicar(n, _base())
    assert not m["Resolvida"].any() and (m["EntregaStatus"] == "Sem informação").all()


def test_atualizar_guarda_junta_e_conta_mudancas(tmp_path):
    novo = _base(("1", "transito", "Em trânsito", None, 10, "", "", "", "", 0, pd.Timestamp("2026-12-09"), "a"))
    r = status_base.atualizar(novo, "a.xlsx", pd.Timestamp("2026-12-10"))
    assert r["novas"] == 1 and r["mudaram"] == 0
    mais = _base(("1", "entregue", "Entregue", None, 10, "", "", "", "", 0, pd.Timestamp("2026-12-10"), "b"),
                 ("2", "retorno", "Retorno total", "SEM PEDIDO", 5, "", "", "", "", 0, pd.Timestamp("2026-12-10"), "b"))
    r = status_base.atualizar(mais, "b.xlsx", pd.Timestamp("2026-12-10"))
    assert r["novas"] == 1 and r["mudaram"] == 1 and r["notas_guardadas"] == 2
    g = status_base.carregar().set_index("NF")
    assert g.at["1", "categoria"] == "entregue"
    # base antiga não desfaz o que já está mais novo
    status_base.atualizar(_base(("1", "transito", "Em trânsito", None, 10, "", "", "", "", 0, pd.Timestamp("2026-12-01"), "c")), "c", pd.Timestamp("2026-12-10"))
    assert status_base.carregar().set_index("NF").at["1", "categoria"] == "entregue"
    status_base.limpar()
    assert status_base.carregar().empty


def test_prune_de_notas_antigas():
    velho = _base(("9", "entregue", "Entregue", None, 1, "", "", "", "", 0, pd.Timestamp("2026-01-01"), "a"))
    r = status_base.atualizar(velho, "a", pd.Timestamp("2026-12-10"))
    assert r["notas_guardadas"] == 0


def test_resumo_entregue_nao_entregue_em_notas_e_caixas():
    n = _notas({1: [("WMS", A, "A", 100, ""), ("TENDA", X, "B", 50, ""), ("DAVO", "DAVO", "C", 30, "")]})
    base = _base(("1", "entregue", "Entregue", None, 1, "", "", "", "", 0, None, "x"), ("2", "retorno", "Retorno total", "SEM PEDIDO", 1, "", "", "", "", 0, None, "x"))
    r = pag_entrega.resumo(status_base.aplicar(n, base))
    assert r["Entregue"] == dict(notas=1, cx=100.0) and r["Retornou"] == dict(notas=1, cx=50.0) and r["Pendente"] == dict(notas=1, cx=30.0)


def test_retornos_por_rede_e_motivo():
    b = _base(("1", "retorno", "Retorno total", "NOTA VENCIDA ", 40, "7", "ATACADAO BB", "osasco", "WMS", 0, None, "x"),
              ("2", "retorno", "Retorno total", "SEM PEDIDO", 10, "7", "CARREFOUR BB", "barueri", "CARREFOUR", 0, None, "x"),
              ("3", "entregue", "Entregue", None, 50, "7", "ATACADAO BB", "osasco", "WMS", 0, None, "x"))
    r = pag_retornos.preparar(b)
    pr = pag_retornos.por_grupo(r, "rede").set_index("rede")
    assert pr.at["Atacadão", "cx_ret"] == 40 and pr.at["Atacadão", "cx_total"] == 90 and round(pr.at["Atacadão", "taxa"]) == 44
    pm = pag_retornos.por_grupo(r, "motivo").set_index("motivo")
    assert pm.at["NOTA VENCIDA", "cx_ret"] == 40


def test_pontos_do_mapa_somam_as_caixas():
    n = status_base.aplicar(_notas({1: [("WMS", A, "SAO PAULO", 100, ""), ("TENDA", X, "CAMPINAS", 50, "")]}),
                            _base(("1", "entregue", "Entregue", None, 1, "", "", "", "", 0, None, "x")))
    for por in pag_entrega.AGRUPAR:
        g, falta = pag_entrega.pontos(n, por)
        assert not falta and g["cx"].sum() == 150 and g["cx_ent"].sum() == 100


def test_cd_guarulhos_e_a_origem_padrao():
    from src import geo
    o = geo.localizar(config.ORIGEM_PADRAO)
    assert o is not None and "Guarulhos" in o[0] and abs(o[1] - config.CD_LAT) < 1e-6


def test_paginas_abrem_com_base_carregada():
    from streamlit.testing.v1 import AppTest

    def app():
        import sys
        sys.path.insert(0, "")
        import pandas as pd
        from src import pag_criticos, pag_entrega, pag_retornos, status_base
        from test_volume_e_prazo import _notas as nt
        n = nt({1: [("HIGA PRODUTOS ALIMENTICIOS", "ATC SPIII", "CAMPINAS", 1539, ""), ("PAGUE MENOS COMERCIO", "PAGUE MENOS", "SAO PAULO", 30, "")],
                2: [("WMS SUPERMERCADOS", "ATACADAO BB", "OSASCO", 200, ""), ("CARREFOUR COM", "CARREFOUR BB", "BARUERI", 100, "")],
                3: [("WMS", "ATACADAO BB", "OSASCO", 10, ""), ("CARREFOUR COM", "CARREFOUR BB", "BARUERI", 10, "")]})
        b = pd.DataFrame([("3", "entregue", "Entregue", None, 10, "3", "ATACADAO BB", "Osasco", "WMS", 0, None, "x"),
                          ("4", "entregue", "Entregue", None, 10, "3", "CARREFOUR BB", "Barueri", "C", 0, None, "x"),
                          ("5", "retorno", "Retorno total", "SEM PEDIDO", 200, "2", "ATACADAO BB", "Osasco", "WMS", 0, pd.Timestamp("2026-12-09"), "x"),
                          ("6", "retorno", "Retorno total", "NOTA VENCIDA", 100, "2", "CARREFOUR BB", "Barueri", "C", 0, pd.Timestamp("2026-12-09"), "x")],
                         columns=status_base.COLUNAS)
        status_base.atualizar(b, "t.xlsx", pd.Timestamp("2026-12-10"))
        m = status_base.aplicar(n)
        pag_entrega.quadro(m)
        pag_entrega.mapa_volume(m, True, {"fonte": 12, "mapa": 400}, {})
        pend = status_base.pendentes(m)
        pag_criticos.pagina(pend, "t.xlsx", True, None, todas=m)
        pag_retornos.pagina(True, {})

    at = AppTest.from_function(app, default_timeout=90).run()
    assert not at.exception, [e.value for e in at.exception]
    texto = " ".join(str(x.value) for x in at.markdown)
    assert "tirou" in texto or any("tirou" in str(x.value) for x in at.success)
