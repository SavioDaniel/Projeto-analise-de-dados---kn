import pandas as pd

from src import indicadores


def test_conta_por_nota_e_nao_por_linha():
    df = pd.DataFrame({
        "NF": [1, 1, 2, 3], "Load": [10, 10, 10, 11], "Local": ["A"] * 4,
        "Itinerário": ["BR1"] * 4, "Status2": ["Reentrega", "Reentrega", None, "Retorno total"],
        "Ocorrencia": ["X", "X", None, "Y"],
    })
    k = indicadores.kpis(indicadores.por_nota(df))
    assert k["Total de notas"] == 3 and k["Total de loads"] == 2
    assert k["Reentregas"] == 1 and k["Retornos totais"] == 1
