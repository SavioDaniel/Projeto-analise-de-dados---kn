import pandas as pd

from src import graficos, indicadores


def _notas():
    df = pd.DataFrame({
        "NF": [1, 1, 2, 3, 4], "Load": [10, 10, 10, 11, 11], "Local": list("AABBC"),
        "Itinerário": ["BR1"] * 5, "Status2": ["Reentrega", "Reentrega", None, "Retorno total", None],
        "Ocorrencia": ["X", "X", None, "Y", None], "Valor Total": [10.0, 5.0, 20.0, 7.0, 3.0],
    })
    return indicadores.por_nota(df)


def test_conta_notas_por_grupo_e_junta_o_resto():
    g, ordem = graficos.preparar(_notas(), "Cidade", "Notas", topn=2)
    assert g["valor"].sum() == 4 and "Outros" in set(g["grupo"])


def test_soma_valor_e_divide_por_status():
    g, _ = graficos.preparar(_notas(), "Cidade", "Valor (R$)", cor="Status")
    assert round(g["valor"].sum(), 2) == 45.0
    assert "Sem retorno/reentrega" in set(g["cor"])


def test_medida_loads_conta_loads_sem_repetir():
    g, _ = graficos.preparar(_notas(), "Cidade", "Loads", cor="Status")
    assert g.attrs["tot"].to_dict() == {"A": 1, "B": 2, "C": 1}   # B recebe as loads 10 e 11
