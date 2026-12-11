"""Horário limite para o cliente RECEBER AS NOTAS.

De onde vem o limite de cada entrega (nesta ordem):
  1. a observação da própria nota (coluna Restrições/Obs.: "Recebimento até as 11:00", "das 06 as 11hs"...);
  2. a tabela data/referencias/Horario_Recebimento_NF.xlsx (MERCADO -> RECEBIMENTO NF), achando o mercado
     pelo nome do recebedor e, se não achar, pelo cluster (config.MERCADO_POR_CLUSTER).
Sem nenhum dos dois, a entrega fica "sem limite" e não gera alerta.
"""
import os
import re

import pandas as pd

from . import config, referencias

_RUIDO = {"LTDA", "SA", "S", "A", "DE", "DO", "DA", "DAS", "DOS", "E", "EM", "COM", "COMERCIO", "EIRELI", "ME", "EPP", "CIA",
          "BRASIL", "INDUSTRIA", "SUPERMERCADOS", "SUPERMERCADO", "SUPER", "MERCADO", "MERCADOS", "LOJA", "LOJAS", "REPRESENTACAO",
          "DO", "BRASILEIRA", "COMPANHIA", "GRUPO", "FILIAL", "MATRIZ", "VAREJISTA", "VAREJO"}
_CACHE = {}


def _tokens(txt) -> frozenset:
    return frozenset(t for t in referencias.chave(txt).split() if t not in _RUIDO and len(t) > 1)


def _para_minutos(v):
    if hasattr(v, "hour"):
        return v.hour * 60 + v.minute
    try:
        h, m = str(v).strip().split(":")[:2]
        return int(h) * 60 + int(m)
    except Exception:
        return None


def tabela() -> list:
    """[(mercado, minutos, tokens)] lida do Excel; só relê quando o arquivo é salvo de novo."""
    try:
        mt = os.path.getmtime(config.ARQ_HORARIOS)
    except OSError:
        return []
    if _CACHE.get("mt") == mt:
        return _CACHE["dados"]
    dados = []
    try:
        df = pd.read_excel(config.ARQ_HORARIOS)
        cm = next(c for c in df.columns if referencias.chave(c) == "MERCADO")
        ch = next(c for c in df.columns if referencias.chave(c).startswith("RECEBIMENTO"))
        for m, h in zip(df[cm], df[ch]):
            minutos = _para_minutos(h)
            if pd.notna(m) and minutos is not None:
                dados.append((str(m).strip(), minutos, _tokens(m)))
    except Exception:
        dados = []
    _CACHE.update(mt=mt, dados=dados)
    return dados


def mercado_do(cliente, cluster="", loja="") -> tuple | None:
    """(mercado, minutos) da tabela para este recebedor, ou None."""
    tab = tabela()
    if not tab:
        return None
    por_nome = {referencias.chave(m): (m, h) for m, h, _ in tab}
    alias = config.MERCADO_POR_CLUSTER.get(str(cluster))
    texto = f"{cliente} {loja}"
    for palavra, mercado in config.MERCADO_POR_NOME.items():
        if referencias.chave(palavra) in referencias.chave(texto) and referencias.chave(mercado) in por_nome:
            return por_nome[referencias.chave(mercado)]
    if alias and referencias.chave(alias) in por_nome:
        # Americanas tem dois horários (shopping x rua): o nome da loja decide
        if str(cluster) == "LASA BB" and "SHOPPING" in referencias.chave(texto):
            return por_nome.get(referencias.chave("AMERICANAS - LOJA SHOPPING"))
        return por_nome[referencias.chave(alias)]
    tk = _tokens(texto)
    melhor, pontos = None, 0
    for m, h, tm in tab:
        if tm and tm <= tk and len(tm) >= pontos:           # todas as palavras do mercado aparecem no nome
            melhor, pontos = (m, h), len(tm)
    if melhor:
        return melhor
    tc = _tokens(cluster)
    if tc:
        for m, h, tm in tab:
            if tm == tc:
                return (m, h)
    return None


_HORA = r"(\d{1,2})(?::(\d{2}))?\s*(?:h|hs|hrs)?"
_RE_ATE = re.compile(r"at[eé]\s*(?:as|às|a)?\s*" + _HORA, re.I)
_RE_FAIXA = re.compile(_HORA + r"\s*(?:as|às|a)\s*" + _HORA, re.I)


def da_observacao(texto) -> int | None:
    """'Recebimento até as 11:00' -> 660. 'das 06 as 11hs' -> 660. Ignora o que está entre parênteses
    (ex.: 'NF 08 as 12:00 (mercadoria até as 15:00)' vale 12:00, o horário da NF)."""
    t = re.sub(r"\([^)]*\)", " ", str(texto or ""))
    if not re.search(r"\d", t):
        return None
    m = _RE_ATE.search(t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
    else:
        f = list(_RE_FAIXA.finditer(t))
        if not f:
            return None
        h, mi = int(f[-1].group(3)), int(f[-1].group(4) or 0)
    return h * 60 + mi if 0 <= h <= 23 and 0 <= mi <= 59 else None


def limite(cliente, cluster="", restricao="", loja="") -> dict:
    """{'min': minutos ou None, 'origem': texto, 'mercado': nome na tabela ou ''}."""
    achados = [x for x in (da_observacao(p) for p in str(restricao or "").split("|")) if x is not None]
    obs = min(achados) if achados else None      # várias notas na mesma entrega: vale a mais apertada
    tab = mercado_do(cliente, cluster, loja)
    if obs is not None:
        return dict(min=obs, origem="observação da nota", mercado=tab[0] if tab else "")
    if tab:
        return dict(min=tab[1], origem=f"tabela de horários ({tab[0]})", mercado=tab[0])
    return dict(min=None, origem="sem limite informado", mercado="")
