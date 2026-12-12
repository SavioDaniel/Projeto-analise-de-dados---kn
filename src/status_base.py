"""Base de acompanhamento (status das notas): você arrasta o arquivo, clica em "Atualizar" e o painel
descobre quais notas já foram entregues / retornaram, para tirar as cargas resolvidas dos críticos.

O casamento é pelo número da NF. A base pode ter várias abas (Acompanhamento, Inicial, Final...) e a mesma NF em
várias datas: vale a linha de data mais nova (empate: o status mais avançado). O resultado fica guardado em
data/status_notas.json, então a base não precisa ficar fixa em nenhuma pasta.
"""
import io
import json
import re
import threading
import unicodedata

import pandas as pd

from . import config, estado

_TRAVA = threading.RLock()
DIAS_GUARDAR = 180

# categoria -> (texto na tela, resolvida?, avanço para desempate)
CATEGORIAS = {
    "entregue": ("Entregue", True, 5),
    "parcial": ("Entregue parcial", True, 4),
    "retirado": ("Retirado", True, 4),
    "retorno": ("Retorno total", True, 3),
    "reentrega": ("Reentrega", False, 2),
    "transito": ("Em trânsito", False, 1),
    "pendente": ("Pendente", False, 0),
}
RESOLVIDAS = {k for k, v in CATEGORIAS.items() if v[1]}
COLUNAS = ["NF", "categoria", "status", "ocorrencia", "caixas", "load", "cluster", "cidade", "recebedor", "valor", "data", "aba"]


def _sem_acento(t) -> str:
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode()
    return " ".join(t.lower().split())


def categoria(status) -> str | None:
    """Texto do Status da base -> categoria. None = vazio/desconhecido."""
    t = _sem_acento(status) if pd.notna(status) else ""
    if not t:
        return None
    if "parcial" in t and "entreg" in t:
        return "parcial"
    if "retorno" in t or "devol" in t:
        return "retorno"
    if "reentrega" in t:
        return "reentrega"
    if "retirad" in t:
        return "retirado"
    if "entregue" in t:
        return "entregue"
    if "transito" in t or "rota" in t:
        return "transito"
    return "pendente"


def _nf(v) -> str:
    """NF como texto só com dígitos: 123, 123.0 e '000123' viram '123'."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    s = str(v).strip()
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".")[0]
    s = re.sub(r"\D", "", s)
    return s.lstrip("0")


def _num(s: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(s):
        return pd.to_numeric(s, errors="coerce")
    t = s.astype("string").str.replace("R$", "", regex=False).str.strip()
    br = t.fillna("").str.contains(",", regex=False)
    t = t.where(~br, t.str.replace(".", "", regex=False).str.replace(",", ".", regex=False))
    return pd.to_numeric(t, errors="coerce")


def _achar(cols: list, *opcoes) -> str | None:
    """Primeira coluna cujo nome (sem acento/maiúscula) é igual a uma das opções; depois, que contém."""
    norm = {c: _sem_acento(c) for c in cols}
    for o in opcoes:
        for c, n in norm.items():
            if n == o:
                return c
    for o in opcoes:
        for c, n in norm.items():
            if o in n:
                return c
    return None


def _com_cabecalho(bruto: pd.DataFrame) -> pd.DataFrame | None:
    """Acha a linha de cabeçalho (a que tem NF e Status) nas primeiras linhas."""
    for i in range(min(15, len(bruto))):
        nomes = [_sem_acento(x) for x in bruto.iloc[i].tolist()]
        if "nf" in nomes and any(n == "status" or n.startswith("status") for n in nomes):
            df = bruto.iloc[i + 1:].copy()
            df.columns = [str(x).strip() if pd.notna(x) else f"col{j}" for j, x in enumerate(bruto.iloc[i])]
            return df.reset_index(drop=True)
    return None


def _normalizar_aba(df: pd.DataFrame, aba: str) -> pd.DataFrame:
    df = df.loc[:, ~pd.Index(df.columns).duplicated()]
    cols = list(df.columns)
    c_nf, c_st = _achar(cols, "nf"), _achar(cols, "status", "status hodie")
    if c_nf is None or c_st is None:
        return pd.DataFrame(columns=COLUNAS)
    get = lambda *o: (lambda c: df[c] if c else pd.Series(pd.NA, index=df.index))(_achar(cols, *o))
    out = pd.DataFrame({
        "NF": df[c_nf].map(_nf),
        "status_txt": df[c_st],
        "ocorrencia": get("ocorrencia").astype("string").str.strip().str.upper(),
        "caixas": _num(get("volumes cxs", "volume cx", "caixas", "quantidade")),
        "load": get("load").map(_nf),
        "cluster": get("cluster").astype("string").str.strip(),
        "cidade": get("local", "cidade").astype("string").str.strip(),
        "recebedor": get("nome do recebedor", "recebedor").astype("string").str.strip(),
        "valor": _num(get("soma de valor total", "valor total", "valor")),
        "data": pd.to_datetime(get("data"), errors="coerce"),
    })
    out["categoria"] = out["status_txt"].map(categoria)
    out["status"] = out["categoria"].map(lambda c: CATEGORIAS[c][0] if c else None)
    out["aba"] = aba
    out = out[(out["NF"] != "") & out["categoria"].notna()]
    return out[COLUNAS].reset_index(drop=True)


def ler(origem, nome: str = "") -> pd.DataFrame:
    """Lê TODAS as abas que tenham NF e Status (ignora abas de painel/texto). `origem` = caminho ou bytes."""
    dados = io.BytesIO(origem) if isinstance(origem, (bytes, bytearray)) else origem
    ext = str(nome or (origem if isinstance(origem, str) else "")).lower()
    if ext.endswith((".csv", ".txt")):
        bruto = {"base": pd.read_csv(dados, header=None, sep=None, engine="python", dtype=object)}
    else:
        bruto = pd.read_excel(dados, sheet_name=None, header=None, dtype=object)
    partes = []
    for aba, b in bruto.items():
        df = _com_cabecalho(b)
        if df is not None and len(df):
            partes.append(_normalizar_aba(df, str(aba)))
    if not partes:
        raise ValueError("Não encontrei uma aba com as colunas NF e Status nesse arquivo.")
    return consolidar(pd.concat(partes, ignore_index=True))


def consolidar(df: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por NF: a de data mais nova; empate = status mais avançado."""
    if df.empty:
        return df
    t = df.assign(_av=df["categoria"].map(lambda c: CATEGORIAS[c][2]), _d=df["data"].fillna(pd.Timestamp(1970, 1, 1)))
    t = t.sort_values(["_d", "_av"], ascending=[False, False], kind="stable").drop_duplicates("NF")
    return t.drop(columns=["_av", "_d"]).reset_index(drop=True)


# ------------------------------------------------------------------ guardar
def carregar() -> pd.DataFrame:
    try:
        d = json.loads(config.ARQ_STATUS.read_text(encoding="utf-8"))
        df = pd.DataFrame(d["linhas"], columns=COLUNAS)
        df["data"] = pd.to_datetime(df["data"], errors="coerce")
        return df
    except Exception:
        return pd.DataFrame(columns=COLUNAS)


def info() -> dict:
    try:
        return json.loads(config.ARQ_STATUS.read_text(encoding="utf-8")).get("info", {})
    except Exception:
        return {}


def atualizar(novo: pd.DataFrame, arquivo: str, agora: pd.Timestamp) -> dict:
    """Junta a base nova ao que já estava guardado (a data mais nova de cada NF vale) e grava.
    Devolve um resumo: quantas NFs novas, quantas mudaram de status."""
    with _TRAVA:
        antigo = carregar()
        ant = dict(zip(antigo["NF"], antigo["categoria"]))
        junto = consolidar(pd.concat([antigo, novo], ignore_index=True)) if len(antigo) else consolidar(novo)
        corte = agora - pd.Timedelta(days=DIAS_GUARDAR)
        junto = junto[junto["data"].isna() | (junto["data"] >= corte)]
        mudou = sum(1 for nf, c in zip(junto["NF"], junto["categoria"]) if nf in ant and ant[nf] != c)
        resumo = dict(arquivo=arquivo, quando=f"{agora:%d/%m/%Y %H:%M}", notas_base=int(len(novo)), notas_guardadas=int(len(junto)),
                      novas=int(sum(1 for nf in novo["NF"] if nf not in ant)), mudaram=int(mudou))
        linhas = junto.assign(data=junto["data"].dt.strftime("%Y-%m-%d")).astype(object).where(junto.notna(), None)
        estado.gravar(config.ARQ_STATUS, json.dumps(dict(info=resumo, linhas=linhas.values.tolist()), ensure_ascii=False))
        return resumo


def limpar() -> None:
    with _TRAVA:
        if config.ARQ_STATUS.exists():
            estado.gravar(config.ARQ_STATUS, json.dumps(dict(info={}, linhas=[])))


# ------------------------------------------------------------------ casar com as notas do Controle
def aplicar(notas: pd.DataFrame, base: pd.DataFrame | None = None) -> pd.DataFrame:
    """Acrescenta às notas: EntregaCat (categoria), EntregaStatus (texto), Resolvida (bool), CaixasBase, OcorrenciaBase.
    Nota que não está na base fica 'Sem informação' e continua pendente."""
    base = carregar() if base is None else base
    n = notas.copy()
    chave = n["NF"].map(_nf)
    if base is None or base.empty:
        n["EntregaCat"], n["EntregaStatus"], n["Resolvida"] = "sem_base", "Sem informação", False
        n["OcorrenciaBase"] = pd.NA
        return n
    b = base.set_index("NF")
    cat = chave.map(b["categoria"])
    n["EntregaCat"] = cat.fillna("sem_base")
    n["EntregaStatus"] = chave.map(b["status"]).fillna("Sem informação")
    n["OcorrenciaBase"] = chave.map(b["ocorrencia"])
    n["Resolvida"] = n["EntregaCat"].isin(RESOLVIDAS)
    return n


def pendentes(notas: pd.DataFrame) -> pd.DataFrame:
    """Só as notas que ainda não foram resolvidas (entrada das cargas críticas)."""
    if "Resolvida" not in notas:
        return notas
    return notas[~notas["Resolvida"]]
