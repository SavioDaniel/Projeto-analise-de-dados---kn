from src import horarios


def test_le_o_horario_da_observacao_da_nota():
    casos = {"Recebimento até as 11:00": 660, " - pão de açucar das 06 as 11hs": 660, "Recebimento das  7 as 11hs": 660,
             "Recebimento da NF 08 as 12:00 (mercadoria até as 15:00)": 720,        # vale o da NF, não o da mercadoria
             "Recebimento até as 17:00. Levar ajudante para descarga.": 1020, "Recebimento até 10:30": 630,
             "Paletiz. Em PBR": None, "-": None, "": None, None: None}
    for texto, esperado in casos.items():
        assert horarios.da_observacao(texto) == esperado, texto


def test_acha_o_mercado_pelo_nome_pelo_cluster_e_pelas_palavras_do_config():
    casos = [("PAGUE MENOS COMERCIO DE PRODUTOS", "PAGUE MENOS", 14 * 60), ("CARREFOUR COMERCIO E INDUSTRIA LTDA", "CARREFOUR BB", 11 * 60),
             ("WMS SUPERMERCADOS DO BRASIL LTDA", "ATACADAO BB", 12 * 60), ("SENDAS DISTRIBUIDORA S/A", "ASSAI BB", 11 * 60),
             ("COMPANHIA BRASILEIRA DE DISTRIBUICAO", "GPA BB", 11 * 60), ("AMERICANAS S.A.", "LASA BB", 17 * 60),
             ("A T DISTRIBUIDORA E REPRESENTACAO D", "ATC SPII", 12 * 60), ("COMERCIAL ZARAGOZA IMPORTACAO E EXP", "ATC SPII", 11 * 60),
             ("DAVO SUPERMERCADOS LTDA", "DAVO", 15 * 60)]
    for nome, cluster, esperado in casos:
        assert horarios.limite(nome, cluster)["min"] == esperado, nome


def test_loja_de_shopping_da_americanas_fecha_mais_cedo():
    assert horarios.limite("AMERICANAS S.A.", "LASA BB", "", "LOJA SHOPPING TABOAO")["min"] == 10 * 60


def test_observacao_da_nota_vale_mais_que_a_tabela():
    r = horarios.limite("DAVO SUPERMERCADOS LTDA", "DAVO", "Recebimento até as 10:00")
    assert r["min"] == 600 and r["origem"] == "observação da nota"
    assert horarios.limite("DAVO SUPERMERCADOS LTDA", "DAVO", "")["origem"].startswith("tabela de horários")


def test_varias_notas_na_mesma_entrega_vale_a_mais_apertada():
    assert horarios.limite("QUALQUER", "", "Recebimento até as 15:00 | Recebimento até as 11:00")["min"] == 660


def test_cliente_desconhecido_fica_sem_limite():
    r = horarios.limite("EMPRESA QUE NAO EXISTE", "SEM CLUSTER", "-")
    assert r["min"] is None and "sem limite" in r["origem"]
