"""Tabelas de apoio que você mantém no Excel (data/referencias): Recebedor -> Cluster e Loja -> Cidade."""
import os
import re
import unicodedata

import pandas as pd

from . import config

SEM_CLUSTER = "SEM CLUSTER"
_CACHE = {}


def chave(t) -> str:
    """'WMS SUPERMERCADOS DO BRASIL LTDA.' e 'wms supermercados do brasil ltda' viram a mesma chave."""
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().upper()
    return " ".join(re.sub(r"[^A-Z0-9 ]", " ", t).split())


def _tabela(caminho, col_chave: str, col_valor: str) -> dict:
    """{chave: valor} lido do Excel; só relê quando o arquivo é salvo de novo."""
    try:
        mtime = os.path.getmtime(caminho)
    except OSError:
        return {}
    ant = _CACHE.get(str(caminho))
    if ant and ant[0] == mtime:
        return ant[1]
    try:
        df = pd.read_excel(caminho)
        ci = next(c for c in df.columns if chave(c) == chave(col_chave))
        cv = next(c for c in df.columns if chave(c) == chave(col_valor))
        dados = {}
        for k, v in zip(df[ci], df[cv]):
            if pd.notna(k) and pd.notna(v) and str(v).strip() not in ("#N/D", "#N/A", ""):
                dados.setdefault(chave(k), str(v).strip())   # se o nome repetir, vale o primeiro
    except Exception:
        dados = {}
    _CACHE[str(caminho)] = (mtime, dados)
    return dados


def clusters() -> dict:
    return _tabela(config.ARQ_CLUSTERS, "Nome do Recebedor", "Cluster")


def cluster_do_nome(nome) -> str:
    c = chave(nome)
    achou = clusters().get(c)
    if achou:
        return achou
    for cluster, pedacos in config.CLUSTER_POR_NOME.items():
        if any(p in c for p in pedacos):
            return cluster
    return SEM_CLUSTER


def cidade_da_loja(loja) -> str | None:
    return _tabela(config.ARQ_LOJAS, "Loja", "Local").get(chave(loja))
