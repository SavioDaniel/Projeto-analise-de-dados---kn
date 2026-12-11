"""Autoriza o KN TrackView a usar o SEU OneDrive (uma vez só).

Antes: registre o aplicativo no Microsoft Entra (veja deploy/GUIA_NUVEM.md) e copie o "ID do aplicativo (cliente)".
Uso:   python scripts/onedrive_autorizar.py <ID_DO_APLICATIVO>  [comum|organizations|consumers|<ID do locatário>]

O script mostra um código e um endereço; você entra com a SUA conta Microsoft no navegador (com seu 2º fator).
A senha nunca passa por este programa. No fim ele imprime o trecho para colar nos Secrets da hospedagem.
"""
import sys
import time

import requests

LOGIN = "https://login.microsoftonline.com"
ESCOPOS = "Files.ReadWrite offline_access"

if len(sys.argv) < 2:
    sys.exit(__doc__)
cliente = sys.argv[1]
tenant = {"comum": "common"}.get(sys.argv[2], sys.argv[2]) if len(sys.argv) > 2 else "common"

r = requests.post(f"{LOGIN}/{tenant}/oauth2/v2.0/devicecode", data={"client_id": cliente, "scope": ESCOPOS}, timeout=20)
if r.status_code != 200:
    sys.exit(f"Não consegui iniciar a autorização: {r.text[:300]}")
d = r.json()
print(f"\n1) Abra: {d['verification_uri']}\n2) Digite o código: {d['user_code']}\n3) Entre com a sua conta e aceite o acesso.\n")
fim = time.time() + int(d.get("expires_in", 900))
while time.time() < fim:
    time.sleep(int(d.get("interval", 5)))
    t = requests.post(f"{LOGIN}/{tenant}/oauth2/v2.0/token", timeout=20, data={
        "client_id": cliente, "grant_type": "urn:ietf:params:oauth:grant-type:device_code", "device_code": d["device_code"]})
    j = t.json()
    if t.status_code == 200:
        print("Autorizado! Cole isto nos Secrets (Streamlit > Settings > Secrets) e NUNCA no GitHub:\n")
        print(f'ONEDRIVE_CLIENT_ID = "{cliente}"\nONEDRIVE_TENANT = "{tenant}"\nONEDRIVE_REFRESH_TOKEN = "{j["refresh_token"]}"')
        sys.exit(0)
    if j.get("error") != "authorization_pending":
        sys.exit(f"Falhou: {j.get('error_description', j)}")
sys.exit("O código expirou. Rode o script de novo.")
