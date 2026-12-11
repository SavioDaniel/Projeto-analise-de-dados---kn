import pandas as pd

from src import andamento, config, recebimento


def _o():
    return dict(lat=-23.55, lon=-46.63, cidade="SAO PAULO")


def _p(i, cidade, lat, lon, limite):
    return dict(parada=f"p{i}", cliente=f"Cliente {i}", cidade=cidade, lat=lat, lon=lon, limite=limite, limite_origem="teste")


# São Paulo -> Campinas ~ 83 km em linha reta: x1,3 / 55 km/h ≈ 118 min. Campinas -> Jundiaí ~ 33 km ≈ 47 min.
CAMPINAS, JUNDIAI = (-22.90, -47.06), (-23.19, -46.88)


def test_o_deslocamento_usa_linha_reta_x_curva_e_mesma_cidade_vale_10_min():
    a, b = _p(1, "SAO PAULO", -23.55, -46.63, None), _p(2, "CAMPINAS", *CAMPINAS, None)
    assert 110 < recebimento.viagem_min(a, b) < 130
    assert recebimento.viagem_min(a, dict(b, cidade="SAO PAULO")) == config.MIN_MESMA_CIDADE


def test_cabe_apertado_e_nao_cabe():
    ps = [_p(1, "CAMPINAS", *CAMPINAS, 11 * 60), _p(2, "JUNDIAI", *JUNDIAI, 12 * 60)]
    ls = recebimento.projetar(_o(), ps, 360, 30)                       # sai 06:00: Campinas ~07:58
    assert [x["situacao"] for x in ls] == ["cabe", "cabe"] and ls[0]["eta"] > 360
    ls = recebimento.projetar(_o(), ps, 8 * 60 + 40, 30)               # sai 08:40: Campinas ~10:38, folga curta
    assert ls[0]["situacao"] == "apertado" and 0 <= ls[0]["folga"] < config.FOLGA_APERTADA_MIN
    ls = recebimento.projetar(_o(), ps, 9 * 60 + 30, 30)               # sai 09:30: Campinas ~11:28 -> perde
    assert ls[0]["situacao"] == "nao_cabe" and ls[0]["atraso_min"] > 0
    assert recebimento.projetar(_o(), [_p(1, "CAMPINAS", *CAMPINAS, None)], 360, 30)[0]["situacao"] == "sem_limite"


def test_parar_num_cliente_empurra_o_proximo_para_depois_do_limite():
    """O caso descrito: parado em um cliente, não dá tempo de chegar ao outro dentro do horário de recebimento."""
    ps = [_p(1, "CAMPINAS", *CAMPINAS, 13 * 60), _p(2, "JUNDIAI", *JUNDIAI, 11 * 60 + 30)]
    assert recebimento.projetar(_o(), ps, 360, 30)[1]["situacao"] == "cabe"
    prog = {"saida": 360, "paradas": {"p1": {"chegou": 8 * 60}}}       # chegou em Campinas 08:00 e ainda descarrega às 11:10
    atrasado = recebimento.projetar(_o(), ps, 360, 30, prog, agora_min=11 * 60 + 10)
    assert atrasado[0]["situacao"] == "descarregando"
    assert atrasado[1]["situacao"] == "nao_cabe" and atrasado[1]["eta"] > 11 * 60 + 30


def test_entrega_marcada_usa_as_horas_reais():
    ps = [_p(1, "CAMPINAS", *CAMPINAS, 11 * 60), _p(2, "JUNDIAI", *JUNDIAI, 12 * 60)]
    prog = {"saida": 400, "paradas": {"p1": {"chegou": 500, "saiu": 520}}}
    ls = recebimento.projetar(_o(), ps, 360, 30, prog, agora_min=525)
    assert ls[0]["situacao"] == "entregue" and ls[0]["eta"] == 500 and ls[0]["saida"] == 520
    assert abs(ls[1]["eta"] - (520 + recebimento.viagem_min(ps[0], ps[1]))) < 1e-6


def test_melhor_ordem_troca_quando_o_outro_cliente_fecha_antes():
    ps = [_p(1, "CAMPINAS", *CAMPINAS, 14 * 60), _p(2, "JUNDIAI", *JUNDIAI, 9 * 60 + 30)]
    atual = recebimento.projetar(_o(), ps, 7 * 60 + 30, 30)
    assert atual[1]["situacao"] == "nao_cabe"                          # Jundiaí fecha 09:30 e ficou para depois de Campinas
    ids, melhor = recebimento.melhor_ordem(_o(), ps, 7 * 60 + 30, 30)
    assert ids == ["p2", "p1"] and all(x["situacao"] != "nao_cabe" for x in melhor)
    assert recebimento._custo(melhor) < recebimento._custo(atual)


def test_avisos_35_e_15_minutos_antes_do_limite_so_para_quem_nao_cabe():
    ps = [_p(1, "CAMPINAS", *CAMPINAS, 11 * 60)]
    pz = pd.DataFrame(recebimento.projetar(_o(), ps, 9 * 60 + 30, 30)).assign(Load=1)      # chega ~11:28: não cabe
    assert pz.iloc[0]["alerta1"] == 11 * 60 - config.ALERTA_1_MIN == 625 and pz.iloc[0]["alerta2"] == 645
    quando = {624: None, 625: 1, 644: 1, 645: 2, 659: 2, 660: "perdido", 700: "perdido"}
    for minuto, tipo in quando.items():
        av = recebimento.avisos(pz, minuto)
        assert (av[0]["tipo"] if av else None) == tipo, minuto
    cabe = pd.DataFrame(recebimento.projetar(_o(), ps, 360, 30)).assign(Load=1)
    assert recebimento.avisos(cabe, 650) == []                          # cabe com folga: nenhum aviso


def test_so_avisa_ao_vivo_se_a_planilha_e_de_hoje():
    from src import tempo
    hoje = pd.Timestamp(tempo.agora().date())
    assert recebimento.arquivo_e_de_hoje(pd.DataFrame({"Entrega": [hoje]}))
    assert not recebimento.arquivo_e_de_hoje(pd.DataFrame({"Entrega": [hoje - pd.Timedelta(days=1)] * 2}))


def test_andamento_grava_chegada_saida_e_desfaz():
    andamento.marcar_saida("a.xlsx", 7, 400)
    andamento.marcar("a.xlsx", 7, "p1", "chegou", 500)
    andamento.marcar("a.xlsx", 7, "p1", "saiu", 530)
    assert andamento.da_load("a.xlsx", 7) == {"saida": 400, "paradas": {"p1": {"chegou": 500, "saiu": 530}}}
    andamento.marcar("a.xlsx", 7, "p1", "chegou", None)                  # desfazer a chegada desfaz a saída também
    assert andamento.da_load("a.xlsx", 7)["paradas"] == {}
    andamento.marcar("a.xlsx", 7, "p2", "saiu", 600)                     # entregou sem marcar a chegada
    assert andamento.da_load("a.xlsx", 7)["paradas"]["p2"] == {"chegou": 600, "saiu": 600}
    andamento.limpar("a.xlsx", 7)
    assert andamento.da_load("a.xlsx", 7) == {"saida": None, "paradas": {}}
