"""Avisos do horário de recebimento: texto, controle do que já foi avisado e envio para o Telegram (opcional).

Cada aviso (1º = 35 min antes do limite, 2º = 15 min antes) é dado UMA vez por entrega e por dia, em qualquer navegador
aberto; o Telegram também recebe uma vez só. O que está "valendo agora" continua aparecendo no topo do painel."""
import json
import threading

from . import config, estado, tempo

_TRAVA = threading.RLock()
ROTULO = {1: "1º aviso", 2: "2º aviso (último)", "perdido": "Limite perdido"}
ICONE = {1: "🟠", 2: "🔴", "perdido": "⛔"}


def titulo(a: dict, icone: bool = True) -> str:
    return f"{ICONE[a['tipo']] + ' ' if icone else ''}{ROTULO[a['tipo']]} · Load {a['load']}"


def texto(a: dict) -> str:
    """Mensagem curta e acionável."""
    base = f"{a['cliente']} ({a['cidade'].title()}): chegada prevista {tempo.hhmm(a['eta'])}, recebe NF até {tempo.hhmm(a['limite'])}"
    if a["tipo"] == "perdido":
        return f"{base}. O limite passou e a entrega não foi concluída."
    return f"{base}. Faltam {max(0, a['faltam']):.0f} min para o limite e a previsão é {a['atraso']:.0f} min depois dele. Reordene ou avise o cliente."


def _chave(fonte, a: dict) -> str:
    return f"{tempo.agora():%Y-%m-%d}|{fonte}|{a['load']}|{a['parada']}|{a['tipo']}"


def _ler() -> dict:
    try:
        return json.loads(config.ARQ_ALERTAS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def novos(fonte, lista: list) -> list:
    """Dos avisos valendo agora, os que ainda ninguém recebeu (e já marca como recebidos)."""
    with _TRAVA:
        dados = _ler()
        hoje = f"{tempo.agora():%Y-%m-%d}"
        dados = {k: v for k, v in dados.items() if k.startswith(hoje)}      # só guarda o dia de hoje
        achados = []
        for a in lista:
            k = _chave(fonte, a)
            if k not in dados:
                dados[k] = tempo.agora().strftime("%H:%M:%S")
                achados.append(a)
        if achados:
            estado.gravar(config.ARQ_ALERTAS, json.dumps(dados, ensure_ascii=False, indent=1))
        return achados


def telegram_ligado() -> bool:
    return bool(config.segredo("TELEGRAM_BOT_TOKEN") and config.segredo("TELEGRAM_CHAT_ID"))


def enviar_telegram(msg: str) -> bool:
    """Manda a mensagem para o chat configurado nos Secrets. Nunca levanta erro (devolve False se falhar)."""
    token, chat = config.segredo("TELEGRAM_BOT_TOKEN"), config.segredo("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    try:
        import requests
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=8,
                          json={"chat_id": chat, "text": msg[:3900]})
        return r.ok
    except Exception:
        return False


def mensagem_telegram(a: dict) -> str:
    return f"KN TrackView\n{titulo(a)}\n{texto(a)}"


JS_PEDIR_PERMISSAO = """(function(){if(!('Notification' in window))return;
 if(Notification.permission==='default') Notification.requestPermission();})();"""


def js_notificacao(lista: list) -> str:
    """Script que mostra a notificação do navegador (aparece mesmo com a aba em segundo plano). Pede permissão uma vez."""
    itens = json.dumps([{"t": titulo(a), "c": texto(a), "id": f"{a['load']}-{a['parada']}-{a['tipo']}"} for a in lista], ensure_ascii=False)
    return f"""(function(){{
 var itens={itens};
 if(!('Notification' in window)) return;
 function mostrar(){{itens.forEach(function(i){{try{{new Notification(i.t,{{body:i.c,tag:i.id,requireInteraction:true}});}}catch(e){{}}}});}}
 if(Notification.permission==='granted') mostrar();
 else if(Notification.permission!=='denied') Notification.requestPermission().then(function(p){{if(p==='granted') mostrar();}});
}})();"""
