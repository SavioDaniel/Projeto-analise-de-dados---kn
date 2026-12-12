"""Cada teste usa uma pasta de dados própria: nada do que o teste grava mexe nos seus arquivos de verdade."""
import pytest

from src import auth, config


@pytest.fixture(autouse=True)
def dados_isolados(tmp_path, monkeypatch):
    for nome in ("ARQ_USUARIOS", "ARQ_ANDAMENTO", "ARQ_ALERTAS", "ARQ_ENTREGAS", "ARQ_ORDENS", "ARQ_OCORRENCIAS", "ARQ_STATUS"):
        monkeypatch.setattr(config, nome, tmp_path / f"{nome.lower()}.json")
    auth._FALHAS.clear()      # o bloqueio por tentativas erradas não passa de um teste para o outro
    return tmp_path
