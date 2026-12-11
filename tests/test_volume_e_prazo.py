import pandas as pd

from src import alertas, config, redes


def _notas(cargas):
    """cargas = {load: [(cliente, cluster, cidade, volume, restricao)]}"""
    linhas, nf = [], 1
    for load, paradas in cargas.items():
        for i, (cli, cluster, cidade, vol, obs) in enumerate(paradas):
            linhas.append(dict(NF=nf, Load=load, Cliente=cli, Local=cidade, Cnpj=f"{load}{i}", Cluster=cluster, Agendamento="Com agendamento",
                               Ocorrencia=None, Status=None, Valor=100.0, Peso=10.0, Volume=vol, Pallets=vol / 150, Restricao=obs))
            nf += 1
    return pd.DataFrame(linhas)


A, C, X = "ATACADAO BB", "CARREFOUR BB", "TENDA ATACADO"


def test_preferencia_por_volume_so_aparece_com_atacadao_ou_carrefour():
    n = _notas({1: [("WMS SUPERMERCADOS", A, "A", 300, ""), ("CARREFOUR COM", C, "B", 120, "")],
                2: [("TENDA SA", X, "A", 300, ""), ("DAVO", "DAVO", "B", 100, "")],
                3: [("WMS SUPERMERCADOS", A, "A", 300, ""), ("DAVO", "DAVO", "B", 100, "")]})
    av = redes.avaliar_cargas(n).set_index("Load")
    assert av.at[1, "pref_rede"] == "Atacadão" and "Atacadão tem preferência" in av.at[1, "preferencia"]
    assert "300 cx" in av.at[1, "preferencia"] and "120 cx" in av.at[1, "preferencia"]
    assert av.at[2, "preferencia"] == "" and av.at[2, "pref_rede"] == ""          # sem rede: nada neste campo
    assert av.at[3, "pref_rede"] == "Atacadão"


def test_avisa_quando_a_outra_rede_fecha_antes():
    n = _notas({1: [("WMS SUPERMERCADOS", A, "A", 300, ""), ("CARREFOUR COM", C, "B", 120, "")]})
    assert "Carrefour fecha o recebimento antes" in redes.avaliar_cargas(n).iloc[0]["preferencia"]   # 11:00 x 12:00


def test_rede_com_menos_volume_que_o_outro_cliente_nao_tem_preferencia():
    n = _notas({1: [("WMS SUPERMERCADOS", A, "A", 30, ""), ("DAVO", "DAVO", "B", 300, "")]})
    r = redes.avaliar_cargas(n).iloc[0]
    assert r["pref_rede"] == "" and "maior volume é de DAVO" in r["preferencia"]


def test_volume_alto_vira_criterio_e_pesa_mais_com_rede():
    n = _notas({1: [("DAVO", "DAVO", "A", 400, ""), ("TENDA", X, "B", 400, "")],           # alto, sem rede: amarelo
                2: [("WMS", A, "A", 400, ""), ("TENDA", X, "B", 400, "")],                  # alto, com Atacadão: laranja
                3: [("DAVO", "DAVO", "A", 5, ""), ("TENDA", X, "B", 5, "")],
                4: [("DAVO", "DAVO", "A", 5, ""), ("TENDA", X, "B", 5, "")]})
    av = redes.avaliar_cargas(n).set_index("Load")
    assert av.at[1, "nivel"] == 1 and "VOLUME" in av.at[1, "codigos"] and av.at[1, "volume"] == 800
    assert av.at[2, "nivel"] == 2 and av.at[3, "nivel"] == 0 and not av.at[3, "volume_alto"]


def test_horario_de_recebimento_entra_no_nivel_da_carga():
    n = _notas({1: [("DAVO", "DAVO", "A", 5, ""), ("TENDA", X, "B", 5, "")], 2: [("DAVO", "DAVO", "A", 5, "")]})
    pz = pd.DataFrame([
        dict(Load=1, situacao="nao_cabe", cliente="DAVO", eta=11 * 60 + 20, limite=11 * 60, atraso_min=20.0, folga=-20.0),
        dict(Load=1, situacao="cabe", cliente="TENDA", eta=600, limite=700, atraso_min=0.0, folga=100.0),
        dict(Load=2, situacao="apertado", cliente="DAVO", eta=650, limite=660, atraso_min=0.0, folga=10.0)])
    av = redes.avaliar_cargas(n, pz).set_index("Load")
    assert av.at[1, "nivel"] == 2 and "Não dá tempo em DAVO" in av.at[1, "prazo"] and "11:20" in av.at[1, "prazo"]
    assert av.at[2, "nivel"] == 1 and av.at[2, "prazo"].startswith("Apertado")
    pz.loc[0, "atraso_min"] = float(config.PRAZO_VERMELHO_MIN)
    assert redes.avaliar_cargas(n, pz).set_index("Load").at[1, "nivel"] == 3


def test_aviso_so_e_dado_uma_vez_por_entrega():
    a = dict(tipo=1, load=3611, parada="p1", cliente="TENDA", cidade="HORTOLANDIA", eta=700, limite=660, atraso=40, faltam=30, ao_vivo=False)
    assert len(alertas.novos("f.xlsx", [a])) == 1
    assert alertas.novos("f.xlsx", [a]) == []                                        # já avisado
    assert len(alertas.novos("f.xlsx", [dict(a, tipo=2)])) == 1                      # o 2º aviso é outro aviso
    assert "Faltam 30 min" in alertas.texto(a) and "Load 3611" in alertas.titulo(a)


def test_telegram_desligado_sem_segredos_e_nunca_levanta_erro(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert not alertas.telegram_ligado() and alertas.enviar_telegram("oi") is False
