"""Configurações do projeto. Ajuste aqui, sem mexer no resto do código."""
import json
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = RAIZ / "data"
ARQ_CIDADES = PASTA_DADOS / "cidades_sp.csv"
ARQ_GEOJSON_SP = PASTA_DADOS / "sp_estado.geojson"
PASTA_REFERENCIAS = PASTA_DADOS / "referencias"       # tabelas que você mantém no Excel
ARQ_CLUSTERS = PASTA_REFERENCIAS / "CLuster_e_Redes.xlsx"   # Nome do Recebedor -> Cluster
ARQ_LOJAS = PASTA_REFERENCIAS / "Loja.xlsx"                 # Loja -> Local (cidade)
ARQ_CIDADES_CACHE = PASTA_DADOS / "cidades_cache.json"      # cidades achadas pela internet
ARQ_ENTREGAS = PASTA_DADOS / "entregas_ok.json"             # entregas que você marcou como concluídas
ARQ_ESTADO = PASTA_DADOS / "estado.json"  # guarda a última pasta escolhida
ARQ_OCORRENCIAS = PASTA_DADOS / "ocorrencias.json"
ARQ_ULTIMO_AVISO = PASTA_DADOS / "ultimo_aviso.json"   # o último lembrete disparado (a tela lê daqui)
ARQ_LOCAIS = PASTA_DADOS / "locais.json"                # endereço -> latitude/longitude já encontrados
ARQ_STATUS = PASTA_DADOS / "status_notas.json"          # status das notas (base de acompanhamento)
ARQ_ORDENS = PASTA_DADOS / "ordens.json"                # ordem de entrega escolhida para cada veículo
ARQ_ANDAMENTO = PASTA_DADOS / "andamento.json"          # saída, chegada e saída de cada entrega (marcadas na página Críticos)
ARQ_ALERTAS = PASTA_DADOS / "alertas_enviados.json"     # avisos de horário de recebimento que já foram disparados
ARQ_HORARIOS = PASTA_REFERENCIAS / "Horario_Recebimento_NF.xlsx"   # MERCADO -> horário limite para receber a NF
PASTA_NUVEM = PASTA_DADOS / "nuvem" / "planilhas"       # cópia local das planilhas que estão na pasta do OneDrive
ARQ_NUVEM_TOKEN = PASTA_DADOS / "nuvem_token.json"      # último token de acesso renovado do OneDrive

# Pasta raiz das planilhas (contém as pastas de ano > mês > arquivos .xlsx)
PASTA_PADRAO = os.getenv("PASTA_PLANILHAS", str(PASTA_DADOS / "planilhas"))

# Rotas (OSRM = rota real pelas ruas; Nominatim = acha qualquer cidade de SP pelo nome)
USAR_OSRM = True
OSRM_URL = "https://router.project-osrm.org"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "painel-cargas-sp/1.0"
VELOCIDADE_MEDIA_KMH = 55      # só usada se o OSRM não responder
FATOR_CURVA = 1.3              # distância por estrada ≈ linha reta × 1,3

VERSAO = "2.1.0"
AUTOR = "Sávio Daniel"
SLOGAN = "Delivering progress to society"   # troque aqui se preferir outro slogan
LOGO = RAIZ / "assets" / "logo_kn.png"
ARQ_USUARIOS = PASTA_DADOS / "usuarios.json"

# Regra de cargas críticas: nome na tela -> clusters (da planilha CLuster_e_Redes.xlsx)
REDES = {"Atacadão": ["ATACADAO BB"], "Carrefour": ["CARREFOUR BB"]}
PAR_CRITICO = ("Atacadão", "Carrefour")   # estas duas na mesma carga = crítico
# Se o recebedor não estiver na planilha de clusters, tenta reconhecer pelo nome
CLUSTER_POR_NOME = {"ATACADAO BB": ["WMS SUPERMERCADOS", "ATACADAO"], "CARREFOUR BB": ["CARREFOUR"]}
# Cluster de atenção: quando pelo menos X notas e Y% delas tiveram ocorrência
ATENCAO_MIN_NOTAS, ATENCAO_MIN_PCT = 4, 40
AGENDA_NORMAL_PCT = 60   # cluster em que 60% ou mais das notas têm agendamento "costuma agendar"
EXTENSOES = (".xlsx", ".xlsm", ".xls", ".xlsb", ".csv", ".txt")

# Localização das lojas: o resultado só vale se cair a até X km do centro da cidade (evita cidade errada)
RAIO_CIDADE_KM = 30
RAIOS = {"SAO PAULO": 55}

# Rota de um veículo (Load)
ORIGEM_PADRAO = "CD GUARULHOS"   # CD K+N: Rua Estrela d'Oeste, 124, Parque Industrial do Jardim São Geraldo, A27 e A28, Guarulhos/SP, 07140-030
CD_ENDERECO = "Rua Estrela d'Oeste, 124 · Parque Industrial do Jardim São Geraldo · A27 e A28 · Guarulhos/SP · 07140-030"
# ponto do CD (aproximado, tirado do mapa da rua; para ajustar, edite a linha CD GUARULHOS em data/cidades_sp.csv)
CD_LAT, CD_LON = -23.4410, -46.4997
MIN_PARADA = 30          # minutos parado em cada entrega
MIN_MESMA_CIDADE = 10    # deslocamento entre duas lojas da mesma cidade

COL_STATUS = "Status2"         # Reentrega / Retorno total / Retorno parcial
REFRESH = "200s"               # atualização automática (mín. 3 min p/ não pesar em PC fraco); botão "Recarregar dados agora" força                # de quanto em quanto tempo o painel confere o arquivo

# Cores
COR_ROTA = "#FF6B1A"           # laranja
COR_PETROLEO = "#14A3B8"
COR_PARADA = "#14A3B8"       # entregas no mapa (a rota continua laranja)
CORES_REDE = {"Atacadão": "#D94F9B", "Carrefour": "#3B82F6"}
COR_CIDADE = "#7B8794"
COR_REENTREGA = "#F2A33A"
COR_RETORNO = "#E5534B"
COR_RETORNO_PARCIAL = "#C0558A"
PALETA = [COR_ROTA, COR_PETROLEO, "#4C78C9", COR_REENTREGA, COR_RETORNO_PARCIAL,
          "#4FB286", "#7A6FD6", COR_RETORNO]


def carregar_pasta() -> str:
    try:
        return json.loads(ARQ_ESTADO.read_text(encoding="utf-8"))["pasta"]
    except Exception:
        return PASTA_PADRAO


def salvar_pasta(pasta: str) -> None:
    ARQ_ESTADO.write_text(json.dumps({"pasta": pasta}), encoding="utf-8")


# ---------------------------------------------------------------- horário de recebimento das notas
FUSO = "America/Sao_Paulo"     # o servidor na nuvem costuma usar UTC; o painel sempre conta no horário de São Paulo
SAIDA_PADRAO = "06:00"         # hora em que o veículo sai do CD, se você não informar a real (editável por carga)
ALERTA_1_MIN = 35              # 1º aviso: 35 min antes do limite de recebimento do cliente que não vai dar tempo
ALERTA_2_MIN = 15              # 2º aviso: 15 min antes do limite de recebimento das notas
FOLGA_APERTADA_MIN = 30        # chega com menos de 30 min de folga = "apertado"
PRAZO_VERMELHO_MIN = 60        # perde o limite por mais de 60 min = vermelho (senão laranja)
# Quando o nome do recebedor não bate com a tabela de horários, o cluster aponta o mercado dela
MERCADO_POR_CLUSTER = {
    "ATACADAO BB": "WMS - ATACADÃO", "CARREFOUR BB": "CARREFOUR", "GPA BB": "CBD - PÃO DE AÇUCAR",
    "ASSAI BB": "SENDAS - ASSAI", "LASA BB": "AMERICANAS - LOJAS DE RUA", "SAMS CLUB": "WMS - SAM'S CLUB",
    "TENDA ATACADO": "TENDA", "MAX MUFFATO": "IRMAOS MUFFATO S.A - MAX ATACADISTA", "CIA ZAFFARI": "COMPANHIA ZAFFARI COMERCIO E INDUSTRIA",
    "GIGA": "CENCOSUD - GIGA", "SAO ROQUE": "SÃO ROQUE", "ANDORINHA": "ANDORINHA COM E DISTRIBUICAO LTDA",
    "BERGAMINI": "SUPERMERCADOS BERGAMINI LTDA", "CAVICCHIOLLI": "CAVICCHIOLLI LTDA", "IRMAOS BOA": "IRMÃOS BOA",
    "DAVO": "DAVÓ", "SHIBATA": "SHIBATA", "MAMBO": "MAMBO", "COOP": "COOP", "SONDA": "SONDA", "PAGUE MENOS": "PAGUE MENOS",
    "SAVEGNAGO": "SAVEGNAGO",
}

# Palavra do nome do recebedor -> mercado da tabela (para os nomes que o reconhecimento automático não pega)
MERCADO_POR_NOME = {"A T DISTRIBUIDORA": "A T DISTRIBUIDORA E REPRESENTACAO - PADRÃO", "ZARAGOZA": "COMERCIAL ZARAGOZA - SPANI"}

# ---------------------------------------------------------------- volume
# "Volume" = unidades (coluna Quantidade). Carga de volume alto = no topo das cargas do arquivo e acima do mínimo.
VOLUME_ALTO_PERCENTIL = 75
VOLUME_ALTO_MIN_UN = 40

# ---------------------------------------------------------------- nuvem (OneDrive), alertas no celular e administrador
def segredo(chave: str, padrao: str = "") -> str:
    """Lê um segredo: primeiro das variáveis de ambiente, depois dos Secrets do Streamlit (nunca fica no código)."""
    v = os.getenv(chave)
    if v:
        return v.strip()
    try:
        import streamlit as st
        v = st.secrets.get(chave)
        return str(v).strip() if v else padrao
    except Exception:
        return padrao


ONEDRIVE_PASTA_PLANILHAS = "KN TrackView/Planilhas"   # dentro do seu OneDrive: Ano > Mês > arquivos
ONEDRIVE_PASTA_ESTADO = "KN TrackView/Estado"         # onde o painel guarda ocorrências, ordens, andamento...
NUVEM_DIAS = 45                                       # só baixa planilhas alteradas nos últimos 45 dias
