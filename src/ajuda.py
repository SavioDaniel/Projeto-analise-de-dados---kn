"""Janela de ajuda (botão ❓): você digita a dúvida e aparecem as respostas mais parecidas. Sem IA e sem enviar nada para fora."""
import re
import unicodedata

import streamlit as st

from . import perguntas, ui

# (pergunta, resposta, palavras extras para a busca)
FAQ = [
    ("Como atualizo o status das entregas?",
     "Abra as configurações (seta **»** no canto esquerdo), entre em **📥 Base de acompanhamento**, arraste a base e clique em "
     "**🔄 Atualizar status das entregas**. O painel casa pelo número da NF.", "base acompanhamento planilha arrastar upload atualizar nf"),
    ("Por que uma carga sumiu dos críticos?",
     "Porque a base de status mostrou que as notas dela já foram **entregues, retiradas ou retornadas**. Só as notas pendentes entram na avaliação. "
     "Cargas que ainda têm notas pendentes continuam, avaliadas só com o que falta.", "sumiu desapareceu critico eliminar entregue"),
    ("O que significam os níveis vermelho, laranja e amarelo?",
     "São o grau de atenção da carga: 🔴 crítico, 🟠 alerta, 🟡 atenção e 🟢 OK. Eles consideram redes na carga, quantidade de caixas e horário de "
     "recebimento. As regras completas estão em **Críticos → 📘 Regras e evidências**.", "nivel cor gravidade critica alerta atencao"),
    ("O que é o risco previsto?",
     "É uma estimativa feita **antes** do problema: o painel olha o histórico de retorno, reentrega e entrega parcial de cada cliente e cidade da carga. "
     "Precisa da Base Completa carregada. Fica em **Críticos → 🔮 Risco previsto**. É uma estimativa, não uma certeza.", "previsao previsto historico probabilidade"),
    ("Para que serve o simulador de horário?",
     "Faz o painel fingir que agora é outra hora, para testar os avisos de 35 e 15 minutos sem esperar. Fica em configurações → **⏱️ Recebimento das notas**. "
     "Lembre de desligar depois do teste.", "simular simulador teste hora aviso"),
    ("Como funcionam os avisos de 35 e 15 minutos?",
     "Eles avisam quando falta pouco para o cliente parar de receber notas, comparando o horário previsto de chegada com o limite do cliente. "
     "Só valem ao vivo quando a planilha é de hoje.", "aviso alerta 35 15 minutos limite recebimento horario"),
    ("Como encontro uma Load específica?",
     "Em **Críticos**, use a caixa **🔎 Buscar carga pelo número da Load**. Aceita só parte do número e abre o cartão da carga.", "buscar procurar load carga numero"),
    ("Como vejo a rota e a ordem de entrega de um veículo?",
     "Em **Análise Geral → Mapa e rota**, escolha **Rota de um veículo (Load)**. A ordem de entrega aparece em cartões acima do mapa, com caixas e horário "
     "de chegada. A saída é o CD Guarulhos.", "rota ordem entrega veiculo mapa trajeto"),
    ("Como mudo a ordem de entrega?",
     "Na rota do veículo, abra **✏️ Mudar a ordem de entrega (tabela)** e altere os números da coluna de ordem. Há um botão para voltar à ordem sugerida.", "ordem trocar mudar inverter"),
    ("O que mostra o mapa de volume entregue?",
     "Cada bolha é um grupo (cidade, recebedor, rede ou load). O tamanho é a quantidade de caixas e a cor é a % já entregue. Os filtros em cima mudam o mapa.", "mapa volume entregue bolha filtro"),
    ("O que é Quantidade (caixas)?",
     "É a coluna Quantidade do Controle de senha, em caixas. Ela aparece nos cartões, nos rankings e na prioridade por quantidade.", "quantidade caixas volume cx"),
    ("Como marco uma entrega como concluída na mão?",
     "No cartão da carga, em Críticos, use os botões de **Entregue** de cada parada ou **Marcar todas como entregues**. A marcação fica guardada.", "marcar concluida entregue manual"),
    ("Como funciona a página de Retornos?",
     "Usa a base de status guardada. Conta como caixas retornadas as notas com **Retorno total**. Entrega parcial entra só como nota, porque a base não "
     "informa quantas caixas voltaram. Dá para contar reentrega pelo marcador da página.", "retorno devolucao caixas motivo rede"),
    ("Por que algumas notas aparecem como “Sem informação”?",
     "Porque o número da NF delas não está na base de status. Elas seguem como pendentes.", "sem informacao nota base nf"),
    ("Onde ficam as configurações?",
     "Na seta **»** no canto superior esquerdo. Lá estão planilhas, base de acompanhamento, recebimento das notas, mapa e avisos e sua conta.", "configuracao ajuste barra lateral"),
    ("A página atualiza sozinha? Como forço?",
     "Atualiza sozinha a cada cerca de 3 minutos. Para forçar na hora, use **🔄 Recarregar dados agora** em configurações → Planilhas.", "atualizar recarregar automatico tempo lento"),
    ("Qual a regra da senha?",
     "Mínimo de 6 caracteres, pelo menos uma letra maiúscula e um caractere especial, sem espaços e sem o nome de usuário. "
     "Para trocar a sua, use configurações → seu usuário → **Trocar minha senha**.", "senha usuario login trocar"),
    ("Como ligo a notificação no navegador?",
     "Em configurações → **🗺️ Mapa e avisos**, marque **Notificação no navegador**. O navegador pede sua permissão uma vez.", "notificacao navegador aviso"),
    ("Por quanto tempo o histórico fica guardado?",
     "180 dias. Notas mais antigas saem sozinhas. Se o app hospedado reiniciar antes de o OneDrive estar ligado, é preciso arrastar a base de novo.", "historico guardar dias apagar"),
]


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t)


_PARADAS = {"de", "da", "do", "das", "dos", "a", "o", "as", "os", "um", "uma", "que", "como", "para", "por", "e", "em", "no", "na", "eu", "meu", "minha",
            "qual", "quais", "onde", "posso", "pode", "tem", "fazer", "faco", "vejo", "uso", "usar", "isso", "esse", "essa"}


def buscar(consulta: str, limite: int = 4) -> list:
    """Respostas mais parecidas com o que foi digitado (palavra na pergunta pesa mais que na resposta)."""
    palavras = [w for w in _norm(consulta).split() if w not in _PARADAS and len(w) > 1]
    if not palavras:
        return []
    pontos = []
    for q, a, extra in FAQ:
        nq, na, ne = _norm(q), _norm(a), _norm(extra)
        s = sum(3 * (w in nq) + 2 * (w in ne) + (w in na) for w in palavras)
        if s:
            pontos.append((s, q, a))
    pontos.sort(key=lambda t: -t[0])
    return [(q, a) for _, q, a in pontos[:limite]]


def _mostrar(i: int, ctx) -> None:
    rot, perg, _, fn = perguntas.PERGUNTAS[i]
    try:
        texto, tabela = fn(ctx)
    except Exception as e:      # uma pergunta com problema não pode derrubar a janela
        st.warning(f"Não consegui calcular essa agora ({type(e).__name__}).")
        return
    st.markdown(f"**{perg}**")
    st.markdown(texto)
    if tabela is not None and len(tabela):
        st.dataframe(tabela, hide_index=True, **ui.largura(st.dataframe))


@st.dialog("❓ Pergunte ao painel", width="large")
def janela(ler_dados=None) -> None:
    """`ler_dados` devolve (todas as notas, prazos) ou None; é chamada só quando a janela abre."""
    d = st.text_input("Pergunta", key="ajuda_busca", label_visibility="collapsed",
                      placeholder="Pergunte algo: qual load teve maior retorno? como atualizo o status?")
    dados = ler_dados() if ler_dados else None
    ctx = perguntas.Contexto(*dados) if dados else None
    rot = [p[0] for p in perguntas.PERGUNTAS]
    if ctx is not None:
        esc = st.pills("Perguntas rápidas", rot, key="ajuda_pill", label_visibility="collapsed")
    else:
        esc = None
        st.caption("Carregue uma planilha para liberar as perguntas sobre os números.")
    texto = d.strip()
    if texto:
        achadas = perguntas.achar(texto) if ctx is not None else []
        for i in achadas:
            _mostrar(i, ctx)
        r = buscar(texto, limite=3 if not achadas else 2)
        if r and (not achadas or len(achadas) < 2):
            st.markdown("**Do manual do painel**")
        for q, a in r:
            with st.expander(q, expanded=not achadas and q == r[0][0]):
                st.markdown(a)
        if not achadas and not r:
            st.info("Não encontrei. Tente outras palavras (retorno, risco, status, rota, aviso, senha) ou use um botão acima.")
    elif esc:
        _mostrar(rot.index(esc), ctx)
    else:
        st.caption("Escolha uma pergunta acima, ou digite a sua. Dúvidas sobre como usar o painel também funcionam.")
