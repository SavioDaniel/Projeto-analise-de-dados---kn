"""Baixa o contorno oficial do estado de SP (IBGE) para data/sp_estado.geojson.
Rode uma vez:  python scripts/baixar_geojson_sp.py"""
from pathlib import Path

import requests

URL = ("https://servicodados.ibge.gov.br/api/v3/malhas/estados/35"
       "?formato=application/vnd.geo+json&qualidade=intermediaria")
destino = Path(__file__).resolve().parent.parent / "data" / "sp_estado.geojson"
r = requests.get(URL, timeout=60)
r.raise_for_status()
destino.write_bytes(r.content)
print("Salvo em", destino)
