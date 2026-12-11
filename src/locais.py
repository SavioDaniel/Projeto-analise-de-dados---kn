"""Acha no mapa o endereço de cada recebedor (OpenStreetMap/Nominatim) e guarda o resultado em data/locais.json.

Ordem das tentativas: rua + número -> só a rua -> CEP -> bairro. O resultado só vale se cair perto da cidade
certa; senão (ou sem internet) o ponto fica no centro da cidade e a tela avisa que é aproximado."""
import json
import os
import re
import threading
import time

from . import config, estado, geo

_TRAVA = threading.RLock()
_ULTIMA, _SEM_REDE_ATE = [0.0], [0.0]
CENTRO = "centro da cidade"
_VIAS = {"R": "Rua", "AV": "Avenida", "AVE": "Avenida", "EST": "Estrada", "ESTR": "Estrada", "ROD": "Rodovia",
         "PC": "Praça", "PCA": "Praça", "LRG": "Largo", "TV": "Travessa", "AL": "Alameda", "PRQ": "Parque"}
_TITULOS = {"DR": "Doutor", "PROF": "Professor", "PRF": "Professor", "CEL": "Coronel", "STA": "Santa", "STO": "Santo",
            "GAL": "General", "MAL": "Marechal", "ENG": "Engenheiro", "CAP": "Capitão", "DEP": "Deputado"}
_MIUDAS = {"de", "da", "do", "das", "dos", "e"}


def partes(endereco) -> tuple:
    """'R DOMINGOS PRETTI 170' -> ('Rua Domingos Pretti', '170'). Tira km, sala, conjunto e 'S/N'."""
    e = re.sub(r"\s+", " ", str(endereco or "")).strip().upper()
    e = re.sub(r"\bS/?N\b", "", e)
    e = re.sub(r"\s+K\s*[\d.,]+$", "", e)
    e = re.sub(r"\b(CJ|CONJ|SALA|LJ|LOJA|ANDAR|BLOCO|BL)\b.*$", "", e).strip(" ,-")
    m = re.search(r"[\s,]+(\d{1,5})$", e)
    numero = m.group(1) if m else ""
    if m:
        e = e[: m.start()]
    palavras = e.split()
    if palavras and palavras[0] in _VIAS:
        palavras[0] = _VIAS[palavras[0]]
    palavras = [_TITULOS.get(w, w) for w in palavras]
    rua = " ".join(w if w in _VIAS.values() else (w.lower() if w.lower() in _MIUDAS else w.capitalize()) for w in palavras)
    return rua, numero


def _consultas(cidade, rua, numero, bairro, cep) -> list:
    base = {"city": cidade, "state": "São Paulo", "country": "Brasil"}
    c = []
    if rua and numero:
        c.append(("endereço", dict(base, street=f"{numero} {rua}")))
    if rua:
        c.append(("rua", dict(base, street=rua)))
    if cep:
        c.append(("CEP", {"postalcode": str(cep), "country": "Brasil"}))
    if bairro:
        c.append(("bairro", {"q": f"{bairro}, {cidade}, São Paulo, Brasil"}))
    return c


def _nominatim(params: dict):
    """(lat, lon, nome) ou None se não achou. Levanta ConnectionError se não deu para falar com o servidor."""
    import requests
    espera = 1.1 - (time.time() - _ULTIMA[0])    # regra do serviço gratuito: no máximo 1 consulta por segundo
    if espera > 0:
        time.sleep(espera)
    _ULTIMA[0] = time.time()
    try:
        r = requests.get(config.NOMINATIM_URL, timeout=8, headers={"User-Agent": config.USER_AGENT},
                         params=dict(params, format="json", limit=1, countrycodes="br"))
        r.raise_for_status()
        res = r.json()
    except Exception as e:
        raise ConnectionError(str(e))
    return (float(res[0]["lat"]), float(res[0]["lon"]), res[0].get("display_name", "")) if res else None


def _ler() -> dict:
    try:
        return json.loads(config.ARQ_LOCAIS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _chave(parada, endereco) -> str:
    return f"{parada}|{geo._norm(endereco)}"


def localizar_parada(parada, endereco, bairro, cep, cidade, centro: tuple, buscar: bool = True) -> tuple:
    """(lat, lon, precisao). `centro` = (lat, lon) do centro da cidade, usado como reserva."""
    chave = _chave(parada, endereco)
    with _TRAVA:
        guardado = _ler().get(chave)
    if guardado:
        return guardado[0], guardado[1], guardado[2]
    reserva = (centro[0], centro[1], CENTRO)
    if not buscar or time.time() < _SEM_REDE_ATE[0]:
        return reserva
    rua, numero = partes(endereco)
    raio, achou = config.RAIOS.get(geo._norm(cidade), config.RAIO_CIDADE_KM), reserva
    try:
        for precisao, params in _consultas(cidade.title(), rua, numero, bairro if isinstance(bairro, str) else "", cep):
            r = _nominatim(params)
            if r and geo.haversine_km(r[0], r[1], centro[0], centro[1]) <= raio and geo._norm(cidade) in geo._norm(r[2]):
                achou = (r[0], r[1], precisao)
                break
    except ConnectionError:
        _SEM_REDE_ATE[0] = time.time() + 60     # sem internet: não insiste por 1 minuto (e não guarda o "não achei")
        return reserva
    with _TRAVA:
        dados = _ler()
        dados[chave] = list(achou)
        estado.gravar(config.ARQ_LOCAIS, json.dumps(dados, ensure_ascii=False, indent=1))
    return achou


def esquecer_aproximados(paradas: list) -> None:
    """Apaga os pontos que ficaram no centro da cidade para tentar achar o endereço de novo."""
    with _TRAVA:
        dados = _ler()
        ids = {str(p) for p in paradas}
        novos = {k: v for k, v in dados.items() if not (k.split("|")[0] in ids and v[2] == CENTRO)}
        if len(novos) != len(dados):
            estado.gravar(config.ARQ_LOCAIS, json.dumps(novos, ensure_ascii=False, indent=1))
