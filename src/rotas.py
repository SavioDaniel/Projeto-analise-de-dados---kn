"""Rota de um veículo (Load) com várias entregas: ordem das paradas, tempo e distância."""
import json
import os
import threading

import numpy as np
import pandas as pd

from . import config, estado, geo, locais, redes

_TRAVA = threading.RLock()


# ------------------------------------------------ ordem escolhida (fica salva)
def _ler() -> dict:
    try:
        return json.loads(config.ARQ_ORDENS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar(dados: dict) -> None:
    estado.gravar(config.ARQ_ORDENS, json.dumps(dados, ensure_ascii=False, indent=1))


def carregar_ordem(chave: str):
    return _ler().get(chave)


def salvar_ordem(chave: str, ids: list) -> None:
    with _TRAVA:
        d = _ler()
        d[chave] = [str(i) for i in ids]
        _gravar(d)


def apagar_ordem(chave: str) -> None:
    with _TRAVA:
        d = _ler()
        if d.pop(chave, None) is not None:
            _gravar(d)


def _txt(v) -> str:
    return v if isinstance(v, str) else ""


# ------------------------------------------------ paradas e rota
def paradas_da_load(notas: pd.DataFrame, load) -> pd.DataFrame:
    p = redes.paradas(notas[notas["Load"].astype(str) == str(load)])
    p["parada"] = p["parada"].astype(str)
    return p.reset_index(drop=True)


def com_coordenadas(p: pd.DataFrame, buscar: bool = True):
    """Dá a cada entrega a localização do endereço dela (ou o centro da cidade, se não achar).
    Devolve (paradas com lat/lon/precisao, cidades que não foram achadas)."""
    achadas = {c: geo.localizar(c) for c in p["cidade"].unique()}
    p = p[p["cidade"].map(lambda c: achadas[c] is not None)].copy()
    lat, lon, prec = [], [], []
    for r in p.itertuples():
        c = achadas[r.cidade]
        la, lo, pr = locais.localizar_parada(r.parada, getattr(r, "endereco", ""), getattr(r, "bairro", ""),
                                             getattr(r, "cep", ""), r.cidade, (c[1], c[2]), buscar)
        lat.append(la), lon.append(lo), prec.append(pr)
    p["cidade_nome"] = p["cidade"].map(lambda c: achadas[c][0])
    p["lat"], p["lon"], p["precisao"] = lat, lon, prec
    return p.reset_index(drop=True), sorted(c for c, v in achadas.items() if v is None)


def ordem_sugerida(origem: tuple, p: pd.DataFrame) -> list:
    """Vizinho mais próximo a partir da saída. origem = (lat, lon)."""
    resto, pos, ids = p.reset_index(drop=True), origem, []
    while len(resto):
        d = [geo.haversine_km(pos[0], pos[1], r.lat, r.lon) for r in resto.itertuples()]
        i = int(np.argmin(d))
        ids.append(resto.at[i, "parada"])
        pos = (resto.at[i, "lat"], resto.at[i, "lon"])
        resto = resto.drop(index=i).reset_index(drop=True)
    return ids


def aplicar_ordem(p: pd.DataFrame, ids: list) -> pd.DataFrame:
    """Põe as paradas na ordem dos ids (as que não estiverem na lista vão para o fim)."""
    pos = {str(x): i for i, x in enumerate(ids)}
    return (p.assign(_o=p["parada"].map(lambda x: pos.get(str(x), len(pos))))
            .sort_values("_o", kind="stable").drop(columns="_o").reset_index(drop=True))


def nova_ordem(ids: list, edicoes: dict) -> list:
    """`edicoes` = {posição atual: número digitado}. A entrega editada passa a ocupar exatamente a posição
    digitada (1 = primeira); as demais mantêm a ordem que tinham e ocupam os lugares que sobram."""
    resto = [pid for pos, pid in enumerate(ids) if pos not in edicoes]
    for pos, alvo in sorted(((p, float(v)) for p, v in edicoes.items()), key=lambda x: (x[1], x[0])):
        resto.insert(max(0, min(int(alvo) - 1, len(resto))), ids[pos])
    return resto


def montar(origem: tuple, p: pd.DataFrame, usar_osrm: bool, min_parada: int) -> dict:
    """origem = (nome, lat, lon). Calcula trecho a trecho e o tempo acumulado até cada entrega."""
    pos, linha, acum, km_tot, estimada, linhas = (origem[1], origem[2]), [(origem[2], origem[1])], 0.0, 0.0, False, []
    for i, r in enumerate(p.itertuples(), start=1):
        dest = (r.lat, r.lon)
        if abs(pos[0] - dest[0]) < 1e-6 and abs(pos[1] - dest[1]) < 1e-6:   # mesma cidade
            km, mi, geom = 0.0, (config.MIN_MESMA_CIDADE if i > 1 else 0.0), []
        else:
            leg = geo.melhor_rota(pos, dest, usar_osrm)[0]
            km, mi, geom, estimada = leg["km"], leg["min"], leg["linha"], estimada or leg["estimada"]
        acum += mi + (min_parada if i > 1 else 0)   # a descarga da entrega anterior entra antes do próximo trecho
        km_tot += km
        linha += list(geom[1:]) if geom else []
        linhas.append(dict(ordem=i, parada=r.parada, cliente=r.cliente, loja=_txt(getattr(r, "loja", "")),
                           endereco=_txt(getattr(r, "endereco", "")), cidade=r.cidade_nome, rede=_txt(r.rede),
                           notas=r.notas, lat=r.lat, lon=r.lon, precisao=getattr(r, "precisao", locais.CENTRO),
                           trecho_km=km, trecho_min=mi, chegada_min=acum, tempo=geo.formatar_tempo(acum),
                           saida=geo.formatar_tempo(acum + min_parada)))
        pos = dest
    return dict(tabela=pd.DataFrame(linhas), linha=linha, km=km_tot, chegada_ultima_min=acum, estimada=estimada)
