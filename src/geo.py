"""Coordenadas, busca de cidades e rota (melhor caminho + tempo de viagem)."""
import json
import math
import os
import re
import time
import unicodedata
from functools import lru_cache

import pandas as pd

from . import config, estado

_ACHADAS, _ROTAS = {}, {}   # só guardam sucesso: se a internet cair, tenta de novo depois


def _norm(t) -> str:
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[-'’]", " ", t.upper()).split())   # EMBU-GUACU = EMBU GUACU; D' OESTE = D OESTE


@lru_cache(maxsize=1)
def carregar_cidades() -> pd.DataFrame:
    df = pd.read_csv(config.ARQ_CIDADES)
    df["cidade"] = df["cidade"].map(_norm)
    return df.drop_duplicates("cidade").set_index("cidade")


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = math.radians
    a = (math.sin(r(lat2 - lat1) / 2) ** 2
         + math.cos(r(lat1)) * math.cos(r(lat2)) * math.sin(r(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def formatar_tempo(minutos: float) -> str:
    m = int(round(minutos))
    return f"{m // 60}h {m % 60:02d}min" if m >= 60 else f"{m}min"


def _cache_cidades() -> dict:
    try:
        return json.loads(config.ARQ_CIDADES_CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {}


_ULTIMA_CONSULTA = [0.0]


def localizar(nome: str):
    """(nome, lat, lon) de uma cidade de SP, ou None. Procura primeiro em cidades_sp.csv;
    se não achar, pergunta ao OpenStreetMap (precisa de internet)."""
    chave = _norm(nome)
    if chave in _ACHADAS:
        return _ACHADAS[chave]
    cid = carregar_cidades()
    if chave in cid.index:
        r = cid.loc[chave]
        achou = (r["nome"], float(r["lat"]), float(r["lon"]))
    elif _cache_cidades().get(chave):
        achou = tuple(_cache_cidades()[chave])
    else:
        achou = None
        try:
            import requests
            espera = 1.1 - (time.time() - _ULTIMA_CONSULTA[0])     # o serviço gratuito pede no máximo 1 consulta por segundo
            if espera > 0:
                time.sleep(espera)
            _ULTIMA_CONSULTA[0] = time.time()
            res = requests.get(config.NOMINATIM_URL, timeout=8,
                               headers={"User-Agent": config.USER_AGENT},
                               params={"q": f"{nome}, São Paulo, Brasil", "format": "json",
                                       "limit": 1, "countrycodes": "br"}).json()
            if res and "São Paulo" in res[0]["display_name"]:
                achou = (res[0]["display_name"].split(",")[0], float(res[0]["lat"]), float(res[0]["lon"]))
                dados = _cache_cidades()
                dados[chave] = list(achou)       # guarda para não precisar da internet na próxima vez
                estado.gravar(config.ARQ_CIDADES_CACHE, json.dumps(dados, ensure_ascii=False, indent=1))
        except Exception:
            pass
    if achou:
        _ACHADAS[chave] = achou
    return achou


def _osrm(lat1, lon1, lat2, lon2):
    """Rotas pelas ruas: lista de (km, minutos, ((lon, lat), ...)) ou None se falhar."""
    k = (lat1, lon1, lat2, lon2)
    if k in _ROTAS:
        return _ROTAS[k]
    try:
        import requests
        rs = requests.get(f"{config.OSRM_URL}/route/v1/driving/{lon1},{lat1};{lon2},{lat2}", timeout=10,
                          params={"overview": "full", "geometries": "geojson",
                                  "alternatives": "true"}).json()["routes"]
        _ROTAS[k] = [(r["distance"] / 1000, r["duration"] / 60,
                      tuple(map(tuple, r["geometry"]["coordinates"]))) for r in rs]
        return _ROTAS[k]
    except Exception:
        return None


def melhor_rota(a: tuple, b: tuple, usar_osrm: bool = True) -> list:
    """a e b = (lat, lon). Devolve as rotas possíveis, a mais rápida primeiro."""
    if usar_osrm and (rs := _osrm(*a, *b)):
        out = [{"km": km, "min": mi, "tempo": formatar_tempo(mi), "linha": list(g), "estimada": False}
               for km, mi, g in rs]
        return sorted(out, key=lambda r: r["min"])
    km = haversine_km(*a, *b) * config.FATOR_CURVA
    mi = km / config.VELOCIDADE_MEDIA_KMH * 60
    return [{"km": km, "min": mi, "tempo": formatar_tempo(mi),
             "linha": [(a[1], a[0]), (b[1], b[0])], "estimada": True}]


def pontos_por_cidade(notas: pd.DataFrame):
    """Uma linha por cidade com notas, ocorrências e valor + coordenadas. Devolve (pontos, cidades sem coordenada)."""
    g = notas.groupby("Local").agg(notas=("NF", "count"), problemas=("Status", lambda s: int(s.notna().sum())),
                                   valor=("Valor", "sum") if "Valor" in notas else ("NF", "count")).reset_index()
    achadas = {c: localizar(c) for c in g["Local"]}
    faltam = sorted(c for c, v in achadas.items() if v is None)
    g = g[g["Local"].map(lambda c: achadas[c] is not None)].copy()
    g["nome"] = g["Local"].map(lambda c: achadas[c][0])
    g["lat"] = g["Local"].map(lambda c: achadas[c][1])
    g["lon"] = g["Local"].map(lambda c: achadas[c][2])
    g["pct"] = 100 * g["problemas"] / g["notas"]
    return g, faltam
