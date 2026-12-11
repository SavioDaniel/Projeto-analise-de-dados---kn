"""Dá tempo de chegar antes de o cliente parar de receber as notas?

Para cada veículo (Load) o painel monta a sequência de entregas, estima a hora de chegada em cada uma
(saída do CD + deslocamento + tempo parado em cada cliente) e compara com o horário limite de recebimento.

  Situação de cada entrega
    cabe        chega com folga (mais de FOLGA_APERTADA_MIN minutos antes do limite)
    apertado    chega, mas com menos de FOLGA_APERTADA_MIN minutos de folga
    nao_cabe    a chegada prevista passa do limite
    entregue / descarregando   já marcadas por você (valem as horas reais, não a estimativa)
    sem_limite  não há horário limite conhecido para o cliente

  Avisos (só para entrega que NÃO vai caber)
    1º aviso   ALERTA_1_MIN (35) minutos antes do limite do cliente em risco
    2º aviso   ALERTA_2_MIN (15) minutos antes do limite
    perdido    o limite já passou e a entrega não foi feita

Deslocamento = linha reta × FATOR_CURVA ÷ VELOCIDADE_MEDIA_KMH (mesmo cálculo para todas as cargas, sem internet);
dentro da mesma cidade vale MIN_MESMA_CIDADE. Se você marcar a saída/chegada reais, a previsão passa a partir delas.
"""
import itertools
import os

import pandas as pd

from . import config, geo, redes, rotas, tempo

TEXTO = {"cabe": "🟢 Cabe", "apertado": "🟡 Apertado", "nao_cabe": "🔴 Não dá tempo", "entregue": "✅ Entregue",
         "descarregando": "📦 No cliente", "sem_limite": "⚪ Sem limite"}


def viagem_min(a: dict, b: dict) -> float:
    """Minutos de deslocamento entre dois pontos {lat, lon, cidade}."""
    if a.get("cidade") == b.get("cidade") or (abs(a["lat"] - b["lat"]) < 1e-6 and abs(a["lon"] - b["lon"]) < 1e-6):
        return float(config.MIN_MESMA_CIDADE)
    km = geo.haversine_km(a["lat"], a["lon"], b["lat"], b["lon"]) * config.FATOR_CURVA
    return km / config.VELOCIDADE_MEDIA_KMH * 60


def projetar(origem: dict, paradas: list, saida_min: float, min_parada: float, progresso: dict | None = None,
             agora_min: float | None = None) -> list:
    """`paradas` = [{parada, cliente, cidade, lat, lon, limite}] na ordem de entrega. Devolve uma linha por entrega."""
    prog = (progresso or {}).get("paradas", {})
    real = (progresso or {}).get("saida")
    ao_vivo = real is not None or bool(prog)
    t, pos, linhas = float(real if real is not None else saida_min), origem, []
    for i, s in enumerate(paradas, start=1):
        m = prog.get(str(s["parada"]), {})
        if m.get("saiu") is not None:
            eta, sai, sit = float(m.get("chegou", m["saiu"])), float(m["saiu"]), "entregue"
        elif m.get("chegou") is not None:
            eta = float(m["chegou"])
            sai, sit = max(eta + min_parada, agora_min or 0.0), "descarregando"
        else:
            eta = t + viagem_min(pos, s)
            if ao_vivo and agora_min is not None:
                eta = max(eta, float(agora_min))      # quem ainda não chegou não chega no passado
            sai, sit = eta + min_parada, None
        lim = s.get("limite")
        lim = None if lim is None or pd.isna(lim) else float(lim)
        folga = None if lim is None else lim - eta
        if sit is None:
            sit = "sem_limite" if lim is None else ("nao_cabe" if folga < 0 else "apertado" if folga < config.FOLGA_APERTADA_MIN else "cabe")
        linhas.append(dict(ordem=i, parada=str(s["parada"]), cliente=s["cliente"], cidade=s["cidade"], limite=lim, eta=eta,
                           saida=sai, folga=folga, atraso_min=max(0.0, -folga) if folga is not None else 0.0, situacao=sit,
                           ao_vivo=ao_vivo, alerta1=None if lim is None else lim - config.ALERTA_1_MIN,
                           alerta2=None if lim is None else lim - config.ALERTA_2_MIN,
                           origem_limite=s.get("limite_origem", ""), lat=s["lat"], lon=s["lon"]))
        t, pos = sai, s
    return linhas


def _custo(linhas: list) -> tuple:
    """Quanto pior, maior: (entregas fora do prazo, minutos totais de atraso, hora da última chegada)."""
    ruins = [x for x in linhas if x["situacao"] == "nao_cabe"]
    return len(ruins), sum(x["atraso_min"] for x in ruins), linhas[-1]["saida"] if linhas else 0


def melhor_ordem(origem, paradas, saida_min, min_parada, progresso=None, agora_min=None, max_perm=7):
    """Testa as ordens possíveis (as já feitas ficam no começo) e devolve (ids na melhor ordem, linhas dela).
    Até 7 entregas pendentes testa todas as ordens; acima disso usa 'limite mais cedo primeiro'."""
    prog = (progresso or {}).get("paradas", {})
    feitas = [s for s in paradas if str(s["parada"]) in prog]
    pend = [s for s in paradas if str(s["parada"]) not in prog]
    if len(pend) <= max_perm:
        opcoes = itertools.permutations(pend)
    else:
        opcoes = [sorted(pend, key=lambda s: (s.get("limite") is None, s.get("limite") or 0))]
    melhor, melhor_c = None, None
    for ordem in opcoes:
        ls = projetar(origem, feitas + list(ordem), saida_min, min_parada, progresso, agora_min)
        c = _custo(ls)
        if melhor_c is None or c < melhor_c:
            melhor, melhor_c = ls, c
    melhor = melhor or projetar(origem, paradas, saida_min, min_parada, progresso, agora_min)
    return [x["parada"] for x in melhor], melhor


def _paradas_da_load(notas: pd.DataFrame, load, fonte, origem_ll):
    """Paradas da load com coordenadas (só o que já está guardado, sem internet) e na ordem de entrega."""
    p = rotas.paradas_da_load(notas, load)
    p, _ = rotas.com_coordenadas(p, buscar=False)
    if p.empty:
        return p
    salva = rotas.carregar_ordem(f"{os.path.basename(str(fonte))}|{load}")
    ids = salva or rotas.ordem_sugerida(origem_ll, p)
    return rotas.aplicar_ordem(p, ids)


def detalhe_load(notas: pd.DataFrame, fonte: str, load, origem: str = config.ORIGEM_PADRAO, saida_txt: str = config.SAIDA_PADRAO,
                 dados_andamento: dict | None = None) -> dict | None:
    """Tudo o que `projetar` precisa para UMA load: ponto de saída, entregas na ordem, hora de saída e o que já foi marcado."""
    from . import andamento
    o = geo.localizar(origem)
    if o is None:
        return None
    orig = dict(lat=o[1], lon=o[2], cidade=geo._norm(o[0]))
    p = _paradas_da_load(notas, load, fonte, (orig["lat"], orig["lon"]))
    if p.empty:
        return None
    lista = [dict(parada=r.parada, cliente=r.cliente, cidade=r.cidade, lat=r.lat, lon=r.lon, limite=r.limite,
                  limite_origem=r.limite_origem) for r in p.itertuples()]
    return dict(origem=orig, paradas=lista, saida=tempo.ler_hhmm(saida_txt) or 360,
                progresso=andamento.da_load(fonte, load, dados_andamento))


def avaliar_todas(notas: pd.DataFrame, fonte: str, origem: str = config.ORIGEM_PADRAO, saida_txt: str = config.SAIDA_PADRAO,
                  min_parada: int = config.MIN_PARADA, dados_andamento: dict | None = None,
                  agora_min: float | None = None) -> pd.DataFrame:
    """Uma linha por (load, entrega) com a situação do horário de recebimento. Usa a ordem salva da load, ou a mais curta."""
    linhas = []
    for load in sorted(notas["Load"].dropna().unique()):
        d = detalhe_load(notas, fonte, load, origem, saida_txt, dados_andamento)
        if d is None:
            continue
        for x in projetar(d["origem"], d["paradas"], d["saida"], min_parada, d["progresso"], agora_min):
            x["Load"] = load
            linhas.append(x)
    df = pd.DataFrame(linhas)
    if df.empty:
        df = pd.DataFrame(columns=["Load", "situacao", "eta", "limite", "cliente", "atraso_min", "folga"])
    return df


def arquivo_e_de_hoje(notas: pd.DataFrame) -> bool:
    """Os avisos ao vivo só valem se as entregas da planilha são de hoje (senão seria alarme falso de um arquivo antigo)."""
    if "Entrega" not in notas:
        return True
    d = pd.to_datetime(notas["Entrega"], errors="coerce").dropna()
    return bool(len(d)) and (d.dt.date == tempo.agora().date()).any() if len(d) else True


def avisos(prazos: pd.DataFrame, agora_min: float) -> list:
    """Avisos que estão valendo AGORA. Cada um: dict(tipo 1|2|'perdido', load, parada, cliente, ...)."""
    out = []
    if prazos is None or prazos.empty:
        return out
    for r in prazos.itertuples():
        if r.situacao != "nao_cabe" or pd.isna(r.limite):
            continue
        tipo = "perdido" if agora_min >= r.limite else 2 if agora_min >= r.alerta2 else 1 if agora_min >= r.alerta1 else None
        if tipo is None:
            continue
        faltam = r.limite - agora_min
        out.append(dict(tipo=tipo, load=r.Load, parada=r.parada, cliente=r.cliente, cidade=r.cidade, eta=r.eta, limite=r.limite,
                        atraso=r.atraso_min, faltam=faltam, ao_vivo=bool(r.ao_vivo)))
    return sorted(out, key=lambda a: (a["tipo"] == "perdido", a["faltam"]))
