import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from src import config, ocorrencias as oc


def _com_arquivo_temporario(teste):
    antigo = config.ARQ_OCORRENCIAS
    with tempfile.TemporaryDirectory() as d:
        config.ARQ_OCORRENCIAS = Path(d) / "oc.json"
        try:
            teste()
        finally:
            config.ARQ_OCORRENCIAS = antigo


def test_lembrete_dispara_no_tempo_certo_e_para_quando_o_status_muda():
    def teste():
        oc.registrar("12345", "Cliente sem sistema", "Maria", 10)
        oc.registrar("777", "Pedido expirado", "João", 30)
        df = oc.carregar()
        assert list(df["status"]) == ["Aberto", "Aberto"]          # sempre entra como Aberto
        agora = datetime.now()
        assert oc.coletar_avisos(agora + timedelta(minutes=5)) == []   # ainda não venceu
        itens = oc.coletar_avisos(agora + timedelta(minutes=11))       # só a de 10 min venceu
        assert [(i["oc"], i["motivo"]) for i in itens] == [("12345", "Cliente sem sistema")]
        assert oc.coletar_avisos(agora + timedelta(minutes=12)) == []   # já reagendou +10 min
        assert len(oc.coletar_avisos(agora + timedelta(minutes=22))) == 1
        # muda o status da 12345 -> nunca mais avisa
        ed = oc.carregar().set_index("id")
        ed.loc[1, "status"] = "Entregue"
        assert oc.aplicar_edicoes(ed)
        assert all(i["oc"] != "12345" for i in oc.coletar_avisos(agora + timedelta(hours=5)))
        # volta para Aberto -> recomeça a contar
        ed = oc.carregar().set_index("id")
        ed.loc[1, "status"] = "Aberto"
        oc.aplicar_edicoes(ed)
        assert oc.carregar().set_index("id").loc[1, "proximo_aviso"] != ""
    _com_arquivo_temporario(teste)


def test_html_do_aviso_escapa_texto():
    h = oc.html_aviso([{"oc": "1<b>", "motivo": "a & b"}])
    assert "OC 1&lt;b&gt;" in h and "Motivo da OC: a &amp; b" in h


def test_trocar_status_varias_vezes_como_na_tela():
    """Repete o que a tabela faz: Aberto -> Entregue -> Retorno total -> Aberto, sem travar."""
    def edita(status_novo):
        vista = oc.carregar().set_index("id")
        ed = vista.astype(object).copy()
        ed.iat[0, ed.columns.get_loc("status")] = status_novo   # igual ao callback da página
        return oc.aplicar_edicoes(ed)

    def teste():
        oc.registrar("55", "Motivo X", "Ana", 5)
        assert edita("Entregue") and oc.carregar().loc[0, "proximo_aviso"] == ""
        assert edita("Retorno total") and oc.carregar().loc[0, "status"] == "Retorno total"
        assert edita("Aberto") and oc.carregar().loc[0, "proximo_aviso"] != ""
        assert not edita("Aberto")   # nada mudou
        assert [(i["oc"], i["motivo"]) for i in oc.coletar_avisos(datetime.now() + timedelta(minutes=6))] == [("55", "Motivo X")]
    _com_arquivo_temporario(teste)


def test_aviso_dura_4_segundos_e_retoma_a_animacao():
    assert oc.AVISO_S == 4
    assert "animation-delay:-0.00s" in oc.html_aviso([{"oc": "1", "motivo": "x"}])
    assert "animation-delay:-1.50s" in oc.html_aviso([{"oc": "1", "motivo": "x"}], 1.5)


def test_ocorrencia_guarda_load_e_rede_e_o_aviso_mostra():
    def teste():
        oc.registrar("900", "Veículo atrasado", "Tenda Atacado", 5, "3625", "Atacadão, Carrefour")
        r = oc.carregar().iloc[0]
        assert (r["load"], r["redes"], r["status"]) == ("3625", "Atacadão, Carrefour", "Aberto")
        itens = oc.coletar_avisos(datetime.now() + timedelta(minutes=6))
        assert itens[0]["redes"] == "Atacadão, Carrefour"
        h = oc.html_aviso(itens)
        assert "Load 3625" in h and "Rede: Atacadão, Carrefour" in h
    _com_arquivo_temporario(teste)


def test_aviso_recente_le_o_ultimo_lembrete_do_arquivo():
    antigo = config.ARQ_ULTIMO_AVISO
    with tempfile.TemporaryDirectory() as d:
        config.ARQ_ULTIMO_AVISO = Path(d) / "u.json"
        try:
            assert oc.aviso_recente() == ([], 0.0)
            oc._guardar_aviso([{"oc": "1", "motivo": "x", "load": "", "redes": ""}])
            itens, ts = oc.aviso_recente()
            assert itens[0]["oc"] == "1" and ts > 0
        finally:
            config.ARQ_ULTIMO_AVISO = antigo
