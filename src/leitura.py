"""Procura e lê as planilhas na estrutura  Pasta > Ano > Mês > arquivo.xlsx."""
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import arquivos, config, geo, referencias

PADRAO_DATA = re.compile(r"(\d{2})_(\d{2})_(\d{2})")  # Controle_de_senha_04_12_26


def _data_do_nome(p: Path) -> datetime:
    m = PADRAO_DATA.search(p.stem)
    if m:
        d, mes, a = map(int, m.groups())
        try:
            return datetime(2000 + a, mes, d)
        except ValueError:
            pass
    return datetime.fromtimestamp(p.stat().st_mtime)


def listar_arquivos(raiz: str) -> pd.DataFrame:
    """Todos os arquivos de planilha abaixo da pasta (xlsx, xlsm, xls, xlsb, csv), do mais novo para o mais antigo."""
    base = Path(raiz)
    itens = [
        {"caminho": str(p), "nome": p.name, "data": _data_do_nome(p), "relativo": str(p.relative_to(base))}
        for p in base.rglob("*") if p.is_file() and p.suffix.lower() in config.EXTENSOES and not p.name.startswith("~$")
    ] if base.is_dir() else []
    df = pd.DataFrame(itens, columns=["caminho", "nome", "data", "relativo"])
    return df.sort_values("data", ascending=False, ignore_index=True)


_NUM_BR = re.compile(r"^-?\d{1,3}(\.\d{3})*(,\d+)?$|^-?\d+,\d+$")


def _numero(s: pd.Series) -> pd.Series:
    """Converte para número, inclusive texto no padrão brasileiro ('1.531,00')."""
    if not pd.api.types.is_numeric_dtype(s):
        txt = s.astype("string").str.strip().str.replace("R$", "", regex=False).str.strip()
        br = txt.fillna("").map(lambda v: bool(_NUM_BR.match(v)) and "," in v)
        txt = txt.where(~br, txt.str.replace(".", "", regex=False).str.replace(",", ".", regex=False))
        s = txt
    return pd.to_numeric(s, errors="coerce")


def _padroniza_status(v):
    """'retorno  TOTAL ', 'Retorno Total', 'reentrega' etc. viram o texto oficial."""
    if pd.isna(v):
        return pd.NA
    t = unicodedata.normalize("NFKD", str(v)).encode("ascii", "ignore").decode().lower()
    t = " ".join(t.split())
    if "retorno" in t:
        return "Retorno parcial" if "parcial" in t else "Retorno total"
    if "reentrega" in t:
        return "Reentrega"
    return str(v).strip()


def _acha_coluna_ocorrencia(cols):
    for c in cols:
        if "ocorr" in str(c).lower():
            return c
    return cols[-1] if re.fullmatch(r"\d+(\.\d+)?", str(cols[-1]).strip()) else None   # o título "363129" da sua planilha


def normalizar(df: pd.DataFrame) -> pd.DataFrame:
    df = arquivos.renomear(df)
    df = df.loc[:, [c for c in df.columns if not (str(c).startswith("Unnamed") and df[c].isna().all())]]
    col = _acha_coluna_ocorrencia(list(df.columns))
    df = df.rename(columns={col: "Ocorrencia"}) if col is not None else df.assign(Ocorrencia=pd.NA)
    for obrigatoria in ("NF", "Load"):
        if obrigatoria not in df.columns:
            raise arquivos.ArquivoNaoSuportado(
                f"Não achei a coluna “{obrigatoria}” neste arquivo. Colunas encontradas: {', '.join(map(str, df.columns[:25]))}")
    df = df.dropna(subset=["NF"])
    if "Nome do recebedor" not in df.columns:
        df["Nome do recebedor"] = df["Loja"] if "Loja" in df.columns else ""
    if "Local" not in df.columns:      # sem coluna de cidade: descobre pela Loja (data/referencias/Loja.xlsx)
        if "Loja" not in df.columns:
            raise arquivos.ArquivoNaoSuportado("Não achei a coluna da cidade (Local) nem a da Loja para descobri-la.")
        df["Local"] = df["Loja"].map(lambda x: referencias.cidade_da_loja(x) or "")
    df["Local"] = df["Local"].astype(str).map(geo._norm)
    for c in ("Itinerário", "Veículo", "Bairro", "Loja", "Endereço", "CEP", "CNPJ", "Restrições/Obs.", "Agendamento", "Entrega"):
        if c not in df.columns:
            df[c] = pd.NA if c in ("Agendamento", "Entrega") else ""
    for c in ("Valor Total", "Peso Total", "Pallets", "Quantidade"):
        df[c] = _numero(df[c]) if c in df.columns else 0.0
    if "Material" not in df.columns:
        df["Material"] = 1
    if config.COL_STATUS not in df.columns:
        df[config.COL_STATUS] = pd.NA
    for c in (config.COL_STATUS, "Ocorrencia"):
        df[c] = df[c].astype("string").str.strip()
    df[config.COL_STATUS] = df[config.COL_STATUS].map(_padroniza_status).astype("string")
    df["CNPJ"] = df["CNPJ"].map(lambda v: "" if pd.isna(v) else (
        str(int(v)) if isinstance(v, (int, float)) and float(v).is_integer() else str(v).strip()))
    ag = df["Agendamento"].astype("string").fillna("")
    df["Agend"] = ag.map(lambda s: "Sem agendamento" if (not s.strip() or "sem agend" in s.lower()) else "Com agendamento")
    nomes = df["Nome do recebedor"].astype(str)
    df["Cluster"] = nomes.map({n: referencias.cluster_do_nome(n) for n in nomes.unique()})
    return df


def ler_com_info(origem, nome=None):
    """(tabela pronta para o painel, informações do arquivo: aba, linha do cabeçalho, Power Query...)."""
    df, info = arquivos.ler(origem, nome)
    return normalizar(df), info


def ler_planilha(origem, nome=None) -> pd.DataFrame:
    """`origem` pode ser um caminho ou um arquivo enviado (arrastar e soltar)."""
    return ler_com_info(origem, nome)[0]
