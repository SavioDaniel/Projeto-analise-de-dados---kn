"""Registro de ocorrências (data/ocorrencias.json) e cálculo dos lembretes que estão na hora."""
import html
import json
import os
import sys
import threading
import time
from datetime import datetime, timedelta

import pandas as pd

from . import alertas, config, estado, tempo

STATUS = ["Entregue", "Retorno total", "Retorno parcial", "Reentrega", "Aberto"]
COLUNAS = ["id", "oc", "motivo", "recebedor", "status", "intervalo_min", "criado_em", "atualizado_em", "proximo_aviso",
           "load", "redes"]
FMT = "%Y-%m-%d %H:%M:%S"
AVISO_S = 4   # segundos que a caixa de lembrete fica na tela (precisa bater com o CSS .kn-aviso)
_TRAVA = threading.RLock()   # impede que dois processos do painel gravem ao mesmo tempo


def _txt(dt: datetime) -> str:
    return dt.strftime(FMT)


def _s(v) -> str:
    return "" if pd.isna(v) else str(v).strip()


def carregar() -> pd.DataFrame:
    try:
        df = pd.DataFrame(json.loads(config.ARQ_OCORRENCIAS.read_text(encoding="utf-8")))
    except Exception:
        df = pd.DataFrame()
    for c in COLUNAS:
        if c not in df:
            df[c] = None
    df = df[COLUNAS].copy()
    df["id"] = pd.to_numeric(df["id"], errors="coerce").fillna(0).astype(int)
    df["intervalo_min"] = pd.to_numeric(df["intervalo_min"], errors="coerce").fillna(15).clip(lower=1).astype(int)
    for c in ("oc", "motivo", "recebedor", "status", "criado_em", "atualizado_em", "proximo_aviso", "load", "redes"):
        df[c] = df[c].map(_s).astype(object)
    return df


def salvar(df: pd.DataFrame) -> None:
    estado.gravar(config.ARQ_OCORRENCIAS, df.to_json(orient="records", force_ascii=False, indent=2))


def registrar(oc: str, motivo: str, recebedor: str, intervalo_min: int, load: str = "", redes: str = "") -> None:
    """Toda ocorrência nova entra como 'Aberto' e já começa a contar o tempo do lembrete."""
    with _TRAVA:
        _registrar(oc, motivo, recebedor, intervalo_min, load, redes)


def _registrar(oc, motivo, recebedor, intervalo_min, load="", redes="") -> None:
    df, agora = carregar(), tempo.agora()
    novo = pd.DataFrame([dict(
        id=int(df["id"].max()) + 1 if len(df) else 1, oc=oc.strip(), motivo=motivo.strip(),
        recebedor=recebedor.strip(), status="Aberto", intervalo_min=int(intervalo_min), load=str(load), redes=redes,
        criado_em=_txt(agora), atualizado_em=_txt(agora),
        proximo_aviso=_txt(agora + timedelta(minutes=int(intervalo_min))))])
    salvar(novo if df.empty else pd.concat([df, novo], ignore_index=True))


def aplicar_edicoes(editado: pd.DataFrame) -> bool:
    """`editado` tem o id como índice. Trocar o status para algo diferente de 'Aberto'
    encerra os lembretes; voltar para 'Aberto' ou mudar o intervalo reinicia a contagem."""
    with _TRAVA:
        return _aplicar_edicoes(editado)


def _aplicar_edicoes(editado: pd.DataFrame) -> bool:
    df, agora, mudou = carregar().set_index("id", drop=False), tempo.agora(), False
    for i, l in editado.iterrows():
        if i not in df.index:
            continue
        ant = df.loc[i]
        status = l["status"] if l["status"] in STATUS else ant["status"]
        inter = max(1, int(l["intervalo_min"])) if pd.notna(l["intervalo_min"]) else int(ant["intervalo_min"])
        novos = dict(motivo=_s(l["motivo"]), recebedor=_s(l["recebedor"]), status=status, intervalo_min=inter)
        if all(novos[k] == ant[k] for k in novos):
            continue
        for k, v in novos.items():
            df.at[i, k] = v
        df.at[i, "atualizado_em"] = _txt(agora)
        if novos["status"] != ant["status"] or inter != ant["intervalo_min"]:
            df.at[i, "proximo_aviso"] = _txt(agora + timedelta(minutes=inter)) if status == "Aberto" else ""
        mudou = True
    if mudou:
        salvar(df.reset_index(drop=True))
    return mudou


def coletar_avisos(agora: datetime | None = None) -> list:
    """Ocorrências 'Aberto' cujo lembrete venceu. Já agenda o próximo lembrete de cada uma."""
    with _TRAVA:
        return _coletar_avisos(agora or tempo.agora())


def _coletar_avisos(agora: datetime) -> list:
    df = carregar()
    vence = (df["status"] == "Aberto") & (pd.to_datetime(df["proximo_aviso"], errors="coerce") <= agora)
    if not vence.any():
        return []
    itens = df.loc[vence, ["oc", "motivo", "load", "redes"]].to_dict("records")
    df.loc[vence, "proximo_aviso"] = [_txt(agora + timedelta(minutes=int(m))) for m in df.loc[vence, "intervalo_min"]]
    salvar(df)
    return itens


def html_aviso(itens: list, decorrido: float = 0.0) -> str:
    """Caixa que fica AVISO_S segundos no canto da tela. `decorrido` faz a animação continuar de onde
    parou se a tela for redesenhada no meio do caminho (assim ela não reinicia nem some antes da hora)."""
    def corta(t, n=140):
        return t if len(t) <= n else t[: n - 1] + "…"
    def extra(i):
        partes = ([f"Load {i['load']}"] if i.get("load") else []) + ([f"Rede: {i['redes']}"] if i.get("redes") else [])
        return f"<span>{html.escape(' · '.join(partes))}</span>" if partes else ""
    corpo = "".join(f'<b>OC {html.escape(i["oc"])}</b><span>Motivo da OC: {html.escape(corta(i["motivo"]))}</span>'
                    + extra(i) for i in itens)
    return f'<div class="kn-aviso" style="animation-delay:-{max(0.0, decorrido):.2f}s">{corpo}</div>'


# ---------------------------------------------------------------- vigia: avisa mesmo com o navegador minimizado
STATUS_NOTIF = {"ok": None, "erro": ""}   # mostrado na página, para você saber se o aviso do Windows está ligado


def _guardar_aviso(itens: list) -> None:
    tmp = config.ARQ_ULTIMO_AVISO.with_suffix(".tmp")
    tmp.write_text(json.dumps({"ts": time.time(), "itens": itens}, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, config.ARQ_ULTIMO_AVISO)


def aviso_recente():
    """(itens, momento) do último lembrete, se ele ainda está dentro dos AVISO_S segundos; senão ([], 0)."""
    try:
        d = json.loads(config.ARQ_ULTIMO_AVISO.read_text(encoding="utf-8"))
        if time.time() - d["ts"] < AVISO_S:
            return d["itens"], d["ts"]
    except Exception:
        pass
    return [], 0.0


def _notificar_sistema(itens: list) -> None:
    """Notificação do próprio Windows (aparece com o navegador minimizado ou fechado)."""
    if sys.platform != "win32":      # no servidor (Linux) não existe notificação do Windows: valem a tela e o Telegram
        return
    try:
        from plyer import notification
    except Exception:
        STATUS_NOTIF.update(ok=False, erro="instale a biblioteca plyer:  python -m pip install plyer")
        return
    for i in itens:
        extra = " · ".join(([f"Load {i['load']}"] if i.get("load") else []) + ([f"Rede: {i['redes']}"] if i.get("redes") else []))
        corpo = f"Motivo da OC: {i['motivo']}" + (f"\n{extra}" if extra else "")
        try:
            notification.notify(title=f"OC {i['oc']}", message=corpo[:250], app_name="KN TrackView", timeout=AVISO_S)
            STATUS_NOTIF.update(ok=True, erro="")
        except Exception as e:
            STATUS_NOTIF.update(ok=False, erro=str(e))


def _laco() -> None:
    while True:
        try:
            itens = coletar_avisos()
            if itens:
                _guardar_aviso(itens)
                for i in itens:
                    alertas.enviar_telegram(f"KN TrackView · OC {i['oc']}\nMotivo: {i['motivo']}"
                                            + (f"\nLoad {i['load']}" if i.get("load") else ""))
                threading.Thread(target=_notificar_sistema, args=(itens,), daemon=True).start()
        except Exception:
            pass
        time.sleep(3)


def iniciar_vigia() -> None:
    """Liga (uma vez só) a conferência dos lembretes em segundo plano, independente de qualquer página aberta."""
    if any(t.name == "kn-vigia" and t.is_alive() for t in threading.enumerate()):
        return
    if sys.platform == "win32":
        try:
            import plyer  # noqa: F401
            STATUS_NOTIF.update(ok=True, erro="")
        except Exception:
            STATUS_NOTIF.update(ok=False, erro="instale a biblioteca plyer:  python -m pip install plyer")
    threading.Thread(target=_laco, name="kn-vigia", daemon=True).start()
