"""Abre planilhas em vários formatos (xlsx, xlsm, xls, xlsb, csv) e acha a tabela de dados mesmo quando ela
não está na primeira aba nem na primeira linha (caso comum de arquivos com Power Query)."""
import csv
import io
import os
import zipfile

import pandas as pd

from . import config, referencias
from .referencias import chave

# nome que o painel usa -> outros nomes comuns da mesma coluna
ALIASES = {
    "NF": ["NF", "NOTA FISCAL", "NOTA", "NFE", "NF E", "NUMERO NF", "N NF", "NUMERO DA NOTA"],
    "Load": ["LOAD", "CARGA", "ROMANEIO", "VIAGEM", "LOAD ID", "ID CARGA"],
    "Local": ["LOCAL", "CIDADE", "MUNICIPIO", "CIDADE DESTINO", "CIDADE DE ENTREGA"],
    "Nome do recebedor": ["NOME DO RECEBEDOR", "NOME RECEBEDOR", "CLIENTE", "NOME CLIENTE", "RAZAO SOCIAL",
                          "DESTINATARIO"],   # "Recebedor" sozinho é o código, não o nome
    "Itinerário": ["ITINERARIO", "ROTA"],
    "Veículo": ["VEICULO", "TIPO DE VEICULO", "TIPO VEICULO"],
    "Valor Total": ["VALOR TOTAL", "VALOR", "VL TOTAL", "VALOR NF", "VALOR DA NOTA", "VALOR DA NF"],
    "Peso Total": ["PESO TOTAL", "PESO", "PESO KG", "PESO BRUTO"],
    "Pallets": ["PALLETS", "PALETES", "PALLET", "PALETE"],
    "Quantidade": ["QUANTIDADE", "QTD", "QTDE", "QUANT", "QTD ITENS", "UNIDADES"],
    "Endereço": ["ENDERECO", "ENDERECO ENTREGA", "LOGRADOURO"],
    "CEP": ["CEP"],
    "Status2": ["STATUS2", "STATUS 2", "STATUS DA ENTREGA", "SITUACAO"],
    "Restrições/Obs.": ["RESTRICOES OBS", "RESTRICOES", "OBSERVACOES", "OBS"],
}
_TODAS = {chave(a) for nomes in ALIASES.values() for a in nomes} | {chave(c) for c in ALIASES}


class ArquivoNaoSuportado(ValueError):
    """Mensagem pronta para mostrar na tela."""


def extensao(nome) -> str:
    return os.path.splitext(str(nome))[1].lower()


def _fonte(origem):
    """Devolve uma função que entrega uma fonte nova a cada chamada (caminho ou bytes do arquivo arrastado)."""
    if isinstance(origem, (str, os.PathLike)):
        return lambda: str(origem)
    dados = origem.getvalue() if hasattr(origem, "getvalue") else origem.read()
    return lambda: io.BytesIO(dados)


def _motor(ext: str) -> str:
    motor = {".xlsx": "openpyxl", ".xlsm": "openpyxl", ".xls": "xlrd", ".xlsb": "pyxlsb"}[ext]
    try:
        __import__(motor)
    except ImportError:
        raise ArquivoNaoSuportado(f"Para abrir arquivos {ext} instale a biblioteca: python -m pip install {motor}")
    return motor


def tem_power_query(fonte, ext: str) -> bool:
    if ext not in (".xlsx", ".xlsm", ".xlsb"):
        return False
    try:
        with zipfile.ZipFile(fonte()) as z:
            return any(n.startswith(("xl/connections", "xl/queryTables", "xl/model", "customXml/item")) for n in z.namelist())
    except Exception:
        return False


def _pontos(linha) -> int:
    return sum(1 for v in linha if pd.notna(v) and chave(v) in _TODAS)


def _melhor_cabecalho(amostra: pd.DataFrame):
    """(linha, pontos) da linha que mais parece um cabeçalho de dados."""
    melhor = (0, -1)
    for i in range(len(amostra)):
        p = _pontos(amostra.iloc[i].tolist())
        if p > melhor[1]:
            melhor = (i, p)
    return melhor


def _csv(fonte):
    """(amostra, sep, encoding) de um CSV."""
    for enc in ("utf-8-sig", "latin-1"):
        try:
            f = fonte()
            texto = (open(f, "rb") if isinstance(f, str) else f).read(8000).decode(enc)
            try:
                sep = csv.Sniffer().sniff(texto, delimiters=";,\t|").delimiter
            except csv.Error:
                sep = ";" if texto.count(";") >= texto.count(",") else ","
            return pd.read_csv(fonte(), sep=sep, encoding=enc, header=None, nrows=60, dtype=str,
                               engine="python"), sep, enc
        except UnicodeDecodeError:
            continue
    raise ArquivoNaoSuportado("Não consegui ler o texto deste arquivo (codificação desconhecida).")


def inspecionar(origem, nome=None) -> dict:
    """Descobre formato, aba e linha do cabeçalho. Não lê o arquivo inteiro."""
    nome = nome or (str(origem) if isinstance(origem, (str, os.PathLike)) else getattr(origem, "name", ""))
    ext = extensao(nome)
    if ext not in config.EXTENSOES:
        raise ArquivoNaoSuportado(f"Formato {ext or 'desconhecido'} não suportado. Use: {', '.join(config.EXTENSOES)}")
    fonte = _fonte(origem)
    info = dict(formato=ext, aba=None, linha=0, abas=[], power_query=tem_power_query(fonte, ext),
                editavel=ext in (".xlsx", ".xlsm", ".csv", ".txt"), sep=None, encoding=None)
    if ext in (".csv", ".txt"):
        amostra, info["sep"], info["encoding"] = _csv(fonte)
        info["linha"] = _melhor_cabecalho(amostra)[0]
        return info
    motor = _motor(ext)
    info["abas"] = pd.ExcelFile(fonte(), engine=motor).sheet_names
    melhor = (-1, 0, None)    # (pontos, linha, aba)
    for aba in info["abas"]:
        try:
            amostra = pd.read_excel(fonte(), sheet_name=aba, header=None, nrows=60, engine=motor)
        except Exception:
            continue
        linha, pontos = _melhor_cabecalho(amostra) if len(amostra) else (0, -1)
        if pontos > melhor[0]:
            melhor = (pontos, linha, aba)
    info["aba"], info["linha"] = melhor[2] or (info["abas"][0] if info["abas"] else None), melhor[1]
    return info


def renomear(df: pd.DataFrame) -> pd.DataFrame:
    """Dá às colunas o nome que o painel espera (ex.: 'Cidade' -> 'Local'), sem sobrescrever colunas que já existem."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    por_chave = {chave(c): c for c in df.columns}
    mapa = {}
    for canon, nomes in ALIASES.items():
        if canon in df.columns:
            continue
        for a in nomes:
            if chave(a) in por_chave and por_chave[chave(a)] not in mapa and por_chave[chave(a)] not in ALIASES:
                mapa[por_chave[chave(a)]] = canon
                break
    return df.rename(columns=mapa)


def ler(origem, nome=None):
    """(tabela com os nomes de coluna do painel, informações do arquivo)."""
    info = inspecionar(origem, nome)
    fonte = _fonte(origem)
    if info["formato"] in (".csv", ".txt"):
        df = pd.read_csv(fonte(), sep=info["sep"], encoding=info["encoding"], header=info["linha"], engine="python")
    else:
        df = pd.read_excel(fonte(), sheet_name=info["aba"], header=info["linha"], engine=_motor(info["formato"]))
    return renomear(df), info
