import tempfile
from pathlib import Path

import pandas as pd

from src import arquivos, leitura


def _dados():
    return pd.DataFrame({"Nota Fiscal": [1, 2, 3], "Carga": [10, 10, 11], "Cidade": ["Osasco", "Osasco", "Campinas"],
                         "Cliente": ["A", "B", "C"], "Valor": ["1.531,00", "10,50", "2.000,00"]})


def test_acha_a_tabela_em_outra_aba_e_em_outra_linha_como_no_power_query():
    with tempfile.TemporaryDirectory() as d:
        p = str(Path(d) / "pq.xlsx")
        with pd.ExcelWriter(p) as w:
            pd.DataFrame({"x": ["resumo"]}).to_excel(w, sheet_name="Resumo", index=False)
            _dados().to_excel(w, sheet_name="Consulta", index=False, startrow=3)
        info = arquivos.inspecionar(p)
        assert (info["aba"], info["linha"]) == ("Consulta", 3)
        df, _ = leitura.ler_com_info(p)
        assert list(df["NF"]) == [1, 2, 3] and df["Local"].tolist() == ["OSASCO", "OSASCO", "CAMPINAS"]
        assert round(df["Valor Total"].sum(), 2) == 3541.5           # '1.531,00' virou número


def test_csv_brasileiro_le_com_virgula_decimal_e_acentos():
    with tempfile.TemporaryDirectory() as d:
        p = str(Path(d) / "dados.csv")
        _dados().to_csv(p, sep=";", index=False, encoding="latin-1")
        df, info = leitura.ler_com_info(p)
        assert info["sep"] == ";" and len(df) == 3 and round(df["Valor Total"].sum(), 2) == 3541.5


def test_mensagem_clara_quando_faltam_colunas_ou_formato_errado():
    with tempfile.TemporaryDirectory() as d:
        p = str(Path(d) / "x.xlsx")
        pd.DataFrame({"a": [1]}).to_excel(p, index=False)
        for caminho, trecho in ((p, "Não achei a coluna"), (str(Path(d) / "x.pdf"), "não suportado")):
            try:
                leitura.ler_com_info(caminho)
                assert False
            except arquivos.ArquivoNaoSuportado as e:
                assert trecho in str(e)
