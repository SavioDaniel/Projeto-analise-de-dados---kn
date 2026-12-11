"""Gravação dos arquivos de estado do painel (ocorrências, ordens, andamento...).
Grava no disco de forma segura (arquivo temporário + troca) e avisa a nuvem, se ela estiver ligada,
para guardar uma cópia (a hospedagem gratuita apaga o disco quando reinicia)."""
import os
import threading
from pathlib import Path

_TRAVA = threading.RLock()
_GANCHOS = []          # funções chamadas com o caminho depois de cada gravação


def ao_gravar(fn) -> None:
    if fn not in _GANCHOS:
        _GANCHOS.append(fn)


def gravar(caminho, texto: str) -> None:
    caminho = Path(caminho)
    with _TRAVA:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = caminho.with_suffix(caminho.suffix + ".tmp")
        tmp.write_text(texto, encoding="utf-8")
        os.replace(tmp, caminho)
    for fn in list(_GANCHOS):
        try:
            fn(caminho)
        except Exception:
            pass       # a cópia na nuvem nunca pode derrubar o painel
