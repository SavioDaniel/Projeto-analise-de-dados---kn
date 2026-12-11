"""Entregas que você marca como concluídas na página Críticos (data/entregas_ok.json)."""
import json
import os
import threading

from . import config, estado

_TRAVA = threading.RLock()


def chave(arquivo, load, parada) -> str:
    return f"{os.path.basename(str(arquivo))}|{load}|{parada}"


def carregar() -> dict:
    try:
        return json.loads(config.ARQ_ENTREGAS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def marcar(chaves: list, concluida: bool) -> None:
    with _TRAVA:
        d = carregar()
        for k in chaves:
            if concluida:
                d[k] = True
            else:
                d.pop(k, None)
        estado.gravar(config.ARQ_ENTREGAS, json.dumps(d, ensure_ascii=False, indent=1))
