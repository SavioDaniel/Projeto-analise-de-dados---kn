"""Indicadores e rankings. Tudo é contado por NOTA, não por linha (a planilha
repete a nota uma vez para cada item)."""
import re

import pandas as pd

from . import config

PRIORIDADE = {"Retorno total": 0, "Retorno parcial": 1, "Reentrega": 2}


def _status_da_nota(s: pd.Series):
    """Se as linhas da nota têm status diferentes, vale o mais grave."""
    s = s.dropna()
    return min(s, key=lambda x: PRIORIDADE.get(x, 9)) if len(s) else None


# nome na tabela de notas: (coluna da planilha, como juntar as linhas da nota)
ESPEC = {
    "Load": ("Load", "first"), "Local": ("Local", "first"), "Itinerario": ("Itinerário", "first"),
    "Veiculo": ("Veículo", "first"), "Cliente": ("Nome do recebedor", "first"),
    "Bairro": ("Bairro", "first"), "Cnpj": ("CNPJ", "first"), "Endereco": ("Endereço", "first"), "Cep": ("CEP", "first"), "Loja": ("Loja", "first"), "Agendamento": ("Agend", "first"), "Entrega": ("Entrega", "first"),
    "Cluster": ("Cluster", "first"), "Restricao": ("Restrições/Obs.", "first"),
    "Status": (config.COL_STATUS, _status_da_nota), "Ocorrencia": ("Ocorrencia", "first"),
    "Valor": ("Valor Total", "sum"), "Peso": ("Peso Total", "sum"),
    "Pallets": ("Pallets", "sum"), "Itens": ("Material", "count"), "Volume": ("Quantidade", "sum"),
}


_LIMITE = [re.compile(r"at[eé]\s*(?:as|às)?\s*(\d{1,2})", re.I), re.compile(r"das\s*\d{1,2}\s*(?:as|às|a)\s*(\d{1,2})", re.I)]
FAIXAS_VALOR = [-float("inf"), 500, 1000, 2500, 5000, 10000, float("inf")]
ROTULOS_VALOR = ["até R$ 500", "R$ 500 a 1 mil", "R$ 1 mil a 2,5 mil", "R$ 2,5 mil a 5 mil", "R$ 5 mil a 10 mil", "acima de R$ 10 mil"]


def _limite(texto) -> str:
    """'Recebimento até as 11:00' -> 'até 11h'."""
    for rx in _LIMITE:
        m = rx.search(str(texto or ""))
        if m:
            return f"até {int(m.group(1))}h"
    return "sem limite"


def por_nota(df: pd.DataFrame) -> pd.DataFrame:
    aggs = {k: v for k, v in ESPEC.items() if v[0] in df.columns}
    n = df.groupby("NF", as_index=False).agg(**aggs)
    oc = n["Ocorrencia"].fillna("").astype(str) if "Ocorrencia" in n else pd.Series("", index=n.index)
    n["ComOcorrencia"] = (oc.str.len() > 0).map({True: "Sim", False: "Não"})
    n["Atraso"] = oc.str.contains("ATRASAD").map({True: "Sim", False: "Não"})
    if "Veiculo" in n:
        n["TipoVeiculo"] = n["Veiculo"].fillna("").astype(str).str.split().str[0].replace("", "Sem registro")
    if "Restricao" in n:
        n["Limite"] = n["Restricao"].map(_limite)
    if "Valor" in n:
        n["FaixaValor"] = pd.cut(n["Valor"], FAIXAS_VALOR, labels=ROTULOS_VALOR).astype(str)
    return n


def kpis(notas: pd.DataFrame) -> dict:
    s = notas["Status"]
    return {
        "Total de notas": int(notas["NF"].nunique()),
        "Total de loads": int(notas["Load"].nunique()),
        "Retornos totais": int((s == "Retorno total").sum()),
        "Retornos parciais": int((s == "Retorno parcial").sum()),
        "Reentregas": int((s == "Reentrega").sum()),
        "Valor total": float(notas["Valor"].sum()) if "Valor" in notas else 0.0,
        "Quantidade (caixas)": int(notas["Volume"].sum()) if "Volume" in notas else 0,
    }


def exportar_excel(notas: pd.DataFrame) -> bytes:
    """Notas (já filtradas) em um .xlsx para baixar."""
    import io
    nomes = {"Local": "Cidade", "Itinerario": "Itinerário", "Veiculo": "Veículo",
             "Ocorrencia": "Ocorrência", "Valor": "Valor (R$)", "Peso": "Peso (kg)"}
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        notas.rename(columns=nomes).to_excel(w, index=False, sheet_name="Notas")
    return buf.getvalue()
