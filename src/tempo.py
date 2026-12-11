"""Hora de São Paulo, não importa onde o painel esteja rodando (um servidor na nuvem costuma usar UTC)."""
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config


def agora() -> datetime:
    """Agora, no horário de São Paulo, sem fuso embutido (para comparar com horários do dia)."""
    return datetime.now(ZoneInfo(config.FUSO)).replace(tzinfo=None)


def minutos(dt: datetime) -> int:
    """Minutos desde a meia-noite."""
    return dt.hour * 60 + dt.minute


def hhmm(m: float | None) -> str:
    """630 -> '10:30' (e passa de 24h sem quebrar)."""
    try:
        if m is None or m != m:          # None ou NaN (limite vazio vindo do pandas)
            return "-"
        m = int(round(m))
    except (TypeError, ValueError, OverflowError):
        return "-"
    return f"{(m // 60) % 24:02d}:{m % 60:02d}"


def ler_hhmm(txt) -> int | None:
    """'10:30' -> 630; vazio ou inválido -> None."""
    try:
        h, m = str(txt).strip().split(":")[:2]
        return int(h) * 60 + int(m)
    except Exception:
        return None
