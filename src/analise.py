"""Une as peças que dependem das suas escolhas na barra lateral: horário de recebimento, andamento dos veículos e avisos."""
import json

import pandas as pd
import streamlit as st

from . import alertas, andamento, config, indicadores, recebimento, redes, status_base, tempo

CHAVES = dict(saida="cfg_saida", parado="cfg_parado", origem="cfg_origem", sim="cfg_sim", sim_hora="cfg_sim_hora",
              plano="cfg_plano")


def cfg() -> dict:
    """Configuração do horário de recebimento (vem da barra lateral; tem valor padrão antes dela aparecer)."""
    ss = st.session_state
    def hhmm(v, padrao):
        return v if isinstance(v, str) else (f"{v:%H:%M}" if v is not None else padrao)
    return dict(saida=hhmm(ss.get(CHAVES["saida"]), config.SAIDA_PADRAO), parado=int(ss.get(CHAVES["parado"], config.MIN_PARADA)),
                origem=ss.get(CHAVES["origem"]) or config.ORIGEM_PADRAO.title(), sim=bool(ss.get(CHAVES["sim"], False)),
                sim_hora=hhmm(ss.get(CHAVES["sim_hora"]), "10:30"), plano=bool(ss.get(CHAVES["plano"], True)))


def agora_min(c: dict | None = None) -> int:
    c = c or cfg()
    if c["sim"]:
        m = tempo.ler_hhmm(c["sim_hora"])
        if m is not None:
            return m
    return tempo.minutos(tempo.agora())


@st.cache_data(show_spinner=False, max_entries=6)
def _prazos(notas: pd.DataFrame, fonte: str, origem: str, saida: str, parado: int, andamento_json: str, agora: int) -> pd.DataFrame:
    return recebimento.avaliar_todas(notas, fonte, origem, saida, parado, json.loads(andamento_json), agora)


def prazos(notas: pd.DataFrame, fonte: str, c: dict | None = None) -> pd.DataFrame:
    c = c or cfg()
    return _prazos(notas, str(fonte), c["origem"], c["saida"], c["parado"], json.dumps(andamento.carregar(), sort_keys=True),
                   agora_min(c))


def preparar(df: pd.DataFrame, fonte: str) -> tuple:
    """(notas já com nível da carga e situação de entrega, prazos de recebimento). `df` = planilha lida.
    O risco e os prazos só consideram as notas PENDENTES: o que a base de status já mostra como entregue/retornado
    sai dos críticos (as notas resolvidas continuam na tabela, marcadas como “✅ Resolvida”)."""
    base = status_base.aplicar(indicadores.por_nota(df))
    pend = status_base.pendentes(base)
    if pend.empty:
        pz = pd.DataFrame(columns=["Load", "situacao", "eta", "limite", "cliente", "atraso_min", "folga"])
        enr = pend
    else:
        pz = prazos(pend, fonte)
        enr = redes.enriquecer(pend, pz)
    res = base[base["Resolvida"]].assign(NivelCarga="✅ Resolvida", EntregasCarga=pd.NA, FaixaEntregas="-", VolumeCarga="-",
                                         RedePreferencial="-")
    return pd.concat([enr, res]).sort_index(), pz


def avisos_agora(notas: pd.DataFrame, pz: pd.DataFrame, c: dict | None = None) -> tuple:
    """(lista de avisos valendo agora, motivo de não haver avisos ao vivo ou '')."""
    c = c or cfg()
    if not (c["sim"] or recebimento.arquivo_e_de_hoje(notas)):
        return [], "A planilha é de outro dia: os avisos ao vivo ficam desligados (o plano continua valendo). Use “Simular horário” para testar."
    lista = recebimento.avisos(pz, agora_min(c))
    if not c["plano"]:
        lista = [a for a in lista if a["ao_vivo"]]
    return lista, ""
