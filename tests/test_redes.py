import pandas as pd

from src import redes


def _notas(*cargas):
    """cargas = (load, [(cluster, cidade, agendamento?), ...])"""
    linhas, nf = [], 1
    for load, paradas in cargas:
        for i, p in enumerate(paradas):
            cluster, cidade = p[0], p[1]
            linhas.append(dict(NF=nf, Load=load, Cliente=f"C{load}{i}", Local=cidade, Cnpj=f"{load}{i}", Cluster=cluster,
                               Agendamento=p[2] if len(p) > 2 else "Com agendamento", Ocorrencia=None, Status=None,
                               Valor=100.0, Peso=10.0))
            nf += 1
    return pd.DataFrame(linhas)


def _nivel(av, load):
    return int(av[av["Load"] == load]["nivel"].iloc[0])


def test_regras_do_atacadao_e_do_carrefour():
    A, C, X = "ATACADAO BB", "CARREFOUR BB", "TENDA ATACADO"
    n = _notas(
        (1, [(A, "A")]),                                   # 1 entrega: ok
        (2, [(A, "A"), (A, "B")]),                         # 2 no atacadão: amarelo
        (3, [(A, "A"), (X, "A")]),                         # atacadão + outro: laranja
        (4, [(A, "A"), (X, "A"), (X, "B")]),               # 3 entregas: vermelho
        (5, [(C, "A")]),                                   # carrefour igual: ok
        (6, [(C, "A"), (C, "B")]),                         # amarelo
        (7, [(C, "A"), (X, "B")]),                         # laranja
        (8, [(A, "A"), (C, "A")]),                         # juntos: vermelho
        (9, [(X, "A"), (X, "A"), ("SEM CLUSTER", "B")]),   # sem rede crítica e sem alerta: ok
    )
    av = redes.avaliar_cargas(n)
    assert [_nivel(av, i) for i in range(1, 10)] == [0, 1, 2, 3, 0, 1, 2, 3, 0]


def test_regras_novas_de_cluster():
    n = _notas(
        (1, [("GPA BB", "A"), ("LASA BB", "A")]),                                   # 2 redes BB: laranja
        (2, [("GPA BB", "A"), ("LASA BB", "A"), ("ASSAI BB", "B")]),                # 3 redes BB: vermelho
        (3, [("TENDA ATACADO", "A"), ("TENDA ATACADO", "B"), ("TENDA ATACADO", "C")]),   # 3 cidades: amarelo
        (4, [("TENDA ATACADO", "A", "Sem agendamento"), ("TENDA ATACADO", "A"), ("TENDA ATACADO", "A")]),  # sem agendamento
        (5, [("PAGUE MENOS", "A"), ("PAGUE MENOS", "A")]),                          # nada: ok
    )
    av = redes.avaliar_cargas(n)
    assert [_nivel(av, i) for i in range(1, 6)] == [2, 3, 1, 1, 0]
    assert "AGENDA" in av[av["Load"] == 4]["codigos"].iloc[0] and "FRAC" in av[av["Load"] == 3]["codigos"].iloc[0]


def test_cluster_de_atencao_vem_da_taxa_de_ocorrencia():
    n = _notas((1, [("X", "A")] * 5))
    n["Ocorrencia"] = ["FORA DE HORARIO VEICULO ATRASADO"] * 3 + [None] * 2      # 60% das 5 notas
    s = redes.estatisticas_clusters(n)
    assert bool(s.loc["X", "atencao"]) and s.loc["X", "pct_atraso"] == 60


def test_mesma_loja_duas_vezes_conta_uma_entrega_so():
    n = _notas((1, [("ATACADAO BB", "A")]))
    n = pd.concat([n, n.assign(NF=99)])          # outra nota para o mesmo recebedor (mesmo CNPJ)
    assert _nivel(redes.avaliar_cargas(n), 1) == 0


def test_evidencias_comparam_cargas_com_e_sem_alerta():
    n = _notas((1, [("ATACADAO BB", "A"), ("TENDA ATACADO", "B")]), (2, [("PAGUE MENOS", "A")]))
    n.loc[n["Load"] == 1, "Ocorrencia"] = "X"
    ev = redes.evidencias(redes.avaliar_cargas(n)).set_index("regra")
    assert ev.loc["Todas as cargas", "cargas"] == 2 and ev.loc["Atacadão / Carrefour na carga", "pct_ocorr"] == 100
    assert ev.loc["Cargas sem nenhum alerta", "pct_ocorr"] == 0


def test_rede_pelo_nome_do_recebedor_usa_a_planilha_de_clusters():
    assert redes.rede_do_nome("WMS SUPERMERCADOS DO BRASIL LTDA.") == "Atacadão"
    assert redes.rede_do_nome("carrefour comercio e industria ltda") == "Carrefour"
    assert redes.rede_do_nome("TENDA ATACADO SA") is None       # Tenda é outro cluster, não o Atacadão
    assert redes.rede_do_nome("Zé da Esquina") is None
