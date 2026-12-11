"""O que está acontecendo com cada veículo hoje: hora que saiu do CD e hora que chegou/saiu de cada cliente.
Marcado na página Críticos (botões "Saiu agora", "Cheguei", "Entregue"); tudo em minutos desde a meia-noite.
Arquivo: data/andamento.json  ->  {"planilha|load": {"saida": 360, "paradas": {"cnpj": {"chegou": 540, "saiu": 575}}}}"""
import json
import os
import threading

from . import config, estado

_TRAVA = threading.RLock()


def _chave(fonte, load) -> str:
    return f"{os.path.basename(str(fonte))}|{load}"


def carregar() -> dict:
    try:
        return json.loads(config.ARQ_ANDAMENTO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def da_load(fonte, load, dados: dict | None = None) -> dict:
    d = (dados if dados is not None else carregar()).get(_chave(fonte, load), {})
    return {"saida": d.get("saida"), "paradas": d.get("paradas", {})}


def _alterar(fonte, load, fn) -> None:
    with _TRAVA:
        dados = carregar()
        d = dados.setdefault(_chave(fonte, load), {"saida": None, "paradas": {}})
        fn(d)
        if d.get("saida") is None and not d["paradas"]:
            dados.pop(_chave(fonte, load), None)
        estado.gravar(config.ARQ_ANDAMENTO, json.dumps(dados, ensure_ascii=False, indent=1))


def marcar_saida(fonte, load, minuto) -> None:
    """Hora em que o veículo saiu do CD (None apaga e volta para o plano)."""
    _alterar(fonte, load, lambda d: d.__setitem__("saida", None if minuto is None else int(minuto)))


def marcar(fonte, load, parada, campo: str, minuto) -> None:
    """campo = 'chegou' ou 'saiu'. minuto None apaga a marca."""
    assert campo in ("chegou", "saiu")

    def f(d):
        p = d["paradas"].setdefault(str(parada), {})
        if minuto is None:
            p.pop(campo, None)
            if campo == "chegou":
                p.pop("saiu", None)      # desfazer a chegada desfaz a saída também
            if not p:
                d["paradas"].pop(str(parada), None)
        else:
            p[campo] = int(minuto)
            if campo == "saiu" and "chegou" not in p:
                p["chegou"] = int(minuto)    # entregou sem marcar a chegada: considera a mesma hora
    _alterar(fonte, load, f)


def limpar(fonte, load) -> None:
    _alterar(fonte, load, lambda d: (d.__setitem__("saida", None), d["paradas"].clear()))
