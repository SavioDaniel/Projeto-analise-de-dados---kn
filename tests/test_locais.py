import tempfile
from pathlib import Path

from src import config, geo, locais


def test_limpa_e_expande_enderecos_abreviados():
    assert locais.partes("R DOMINGOS PRETTI 170") == ("Rua Domingos Pretti", "170")
    assert locais.partes("AV DOS REMEDIOS 756") == ("Avenida dos Remedios", "756")
    assert locais.partes("ROD RAPOSO TAVARES K 14,5") == ("Rodovia Raposo Tavares", "")
    assert locais.partes("LRG 13 DE MAIO 542") == ("Largo 13 de Maio", "542")
    assert locais.partes("PROFESSOR GUSTAVO DE GOUVEIA 161")[1] == "161"
    assert locais.partes("R DARWIN 47 CJ 2") == ("Rua Darwin", "47")


def _com_cache_temporario(teste):
    antigo, ar = config.ARQ_LOCAIS, locais._nominatim
    with tempfile.TemporaryDirectory() as d:
        config.ARQ_LOCAIS = Path(d) / "l.json"
        locais._SEM_REDE_ATE[0] = 0
        try:
            teste()
        finally:
            config.ARQ_LOCAIS, locais._nominatim = antigo, ar
            locais._SEM_REDE_ATE[0] = 0


def test_usa_o_endereco_mas_rejeita_resultado_longe_da_cidade():
    sp = (-23.5505, -46.6333)

    def teste():
        chamadas = []

        def falso(params):
            chamadas.append(params)
            if "street" in params and params["street"].startswith("47 "):       # endereço: achou, mas em outra cidade
                return (-22.9099, -47.0626, "Rua Darwin, Campinas, São Paulo")
            if "street" in params:                                              # rua: achou certo
                return (-23.6500, -46.7000, "Rua Darwin, Santo Amaro, São Paulo, Brasil")
            return None
        locais._nominatim = falso
        r = locais.localizar_parada("123", "R DARWIN 47", "SANTO AMARO", "04741-010", "SAO PAULO", sp)
        assert r == (-23.65, -46.70, "rua") and len(chamadas) == 2
        locais.localizar_parada("123", "R DARWIN 47", "SANTO AMARO", "04741-010", "SAO PAULO", sp)
        assert len(chamadas) == 2                                               # segunda vez vem do cache
    _com_cache_temporario(teste)


def test_sem_internet_usa_o_centro_da_cidade_e_nao_grava_o_erro():
    def teste():
        def cai(params):
            raise ConnectionError("sem rede")
        locais._nominatim = cai
        r = locais.localizar_parada("9", "R X 1", "B", "00000-000", "OSASCO", (-23.53, -46.79))
        assert r == (-23.53, -46.79, locais.CENTRO) and not config.ARQ_LOCAIS.exists()
    _com_cache_temporario(teste)


def test_coordenadas_das_cidades_fazem_sentido():
    c = geo.carregar_cidades()
    assert c["lat"].between(-25.32, -19.78).all() and c["lon"].between(-53.11, -44.16).all()   # dentro de SP
    nomes = list(c.index)
    for i, a in enumerate(nomes):                       # nenhuma cidade em cima de outra
        for b in nomes[i + 1:]:
            assert geo.haversine_km(c.at[a, "lat"], c.at[a, "lon"], c.at[b, "lat"], c.at[b, "lon"]) > 2, (a, b)
    def d(a, b):
        return geo.haversine_km(c.at[a, "lat"], c.at[a, "lon"], c.at[b, "lat"], c.at[b, "lon"])
    for a, b, esperado in (("SAO PAULO", "CAMPINAS", 84), ("SAO PAULO", "SANTOS", 59), ("SAO PAULO", "SOROCABA", 85),
                           ("SAO PAULO", "GUARULHOS", 15), ("CAMPINAS", "JUNDIAI", 33)):
        assert abs(d(a, b) - esperado) / esperado < 0.12, (a, b, d(a, b))
