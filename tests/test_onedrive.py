import json
import tempfile
import time
from pathlib import Path

from src import config, onedrive


class Resp:
    def __init__(self, status=200, js=None, content=b"", headers=None):
        self.status_code, self._js, self.content, self.headers = status, js, content, headers or {}
        self.ok = status < 400

    def json(self):
        return self._js


class FakeGraph:
    """Um OneDrive de mentira: pastas e arquivos em memória, com as mesmas respostas do Microsoft Graph."""
    def __init__(self):
        self.arquivos = {}      # caminho -> (bytes, data)
        self.tokens_pedidos = 0
        self.enviados = []

    def post(self, url, data=None, timeout=0, headers=None):
        self.tokens_pedidos += 1
        return Resp(200, {"access_token": f"AT{self.tokens_pedidos}", "expires_in": 3600, "refresh_token": f"RT{self.tokens_pedidos}"})

    def _itens(self, pasta):
        pre = pasta.strip("/") + "/"
        achados, pastas = [], {}
        for c, (b, m) in self.arquivos.items():
            if c.startswith(pre):
                resto = c[len(pre):]
                if "/" in resto:
                    pastas[resto.split("/")[0]] = {"id": "d" + resto.split("/")[0], "name": resto.split("/")[0], "folder": {}}
                else:
                    achados.append({"id": c, "name": resto, "size": len(b), "file": {}, "lastModifiedDateTime": m})
        return list(pastas.values()) + achados

    def get(self, url, headers=None, timeout=0):
        assert headers["Authorization"].startswith("Bearer AT")
        from urllib.parse import unquote
        if "/children" in url:
            pasta = unquote(url.split("root:/")[1].split(":/children")[0])
            itens = self._itens(pasta)
            return Resp(200, {"value": itens}) if itens or any(k.startswith(pasta + "/") for k in self.arquivos) else Resp(404, {})
        if "/items/" in url:
            return Resp(200, content=self.arquivos[unquote(url.split("/items/")[1].split("/content")[0])][0])
        c = unquote(url.split("root:/")[1])
        if c in self.arquivos:
            return Resp(200, {"id": c, "lastModifiedDateTime": self.arquivos[c][1]})
        return Resp(404, {})

    def put(self, url, data=None, headers=None, timeout=0):
        from urllib.parse import unquote
        c = unquote(url.split("root:/")[1].split(":/content")[0])
        self.arquivos[c] = (data, "2026-12-10T12:00:00Z")
        self.enviados.append(c)
        return Resp(201, {})


def _cli(g, d):
    return onedrive.OneDrive("cliente", "RT0", http=g, arq_token=Path(d) / "tok.json")


def test_baixa_so_o_que_mudou_e_ignora_planilha_antiga(monkeypatch):
    agora = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    g = FakeGraph()
    g.arquivos["KN/Planilhas/2026/Dezembro/Controle 05.xlsx"] = (b"AAA", agora)
    g.arquivos["KN/Planilhas/2025/Janeiro/Velho.xlsx"] = (b"BBB", "2025-01-10T10:00:00Z")
    g.arquivos["KN/Planilhas/2026/Dezembro/anotacao.pdf"] = (b"CCC", agora)
    monkeypatch.setattr(onedrive, "pasta_planilhas", lambda: "KN/Planilhas")
    with tempfile.TemporaryDirectory() as d:
        cli, dest = _cli(g, d), Path(d) / "pl"
        r = onedrive.sincronizar_planilhas(True, cli, dest)
        assert r["erro"] == "" and r["baixados"] == 1 and r["ignorados_antigos"] == 1
        assert (dest / "2026/Dezembro/Controle 05.xlsx").read_bytes() == b"AAA"
        assert not (dest / "2025").exists() and not list(dest.rglob("*.pdf"))
        assert onedrive.sincronizar_planilhas(True, cli, dest)["baixados"] == 0          # nada mudou: não baixa de novo
        g.arquivos["KN/Planilhas/2026/Dezembro/Controle 05.xlsx"] = (b"NOVO", "2099-01-01T00:00:00Z")
        assert onedrive.sincronizar_planilhas(True, cli, dest)["baixados"] == 1
        assert (dest / "2026/Dezembro/Controle 05.xlsx").read_bytes() == b"NOVO"


def test_pasta_inexistente_da_mensagem_clara(monkeypatch):
    monkeypatch.setattr(onedrive, "pasta_planilhas", lambda: "Nao/Existe")
    with tempfile.TemporaryDirectory() as d:
        r = onedrive.sincronizar_planilhas(True, _cli(FakeGraph(), d), Path(d) / "pl")
        assert "não existe" in r["erro"]


def test_guarda_o_token_renovado_e_reusa_o_acesso():
    g = FakeGraph()
    with tempfile.TemporaryDirectory() as d:
        cli = _cli(g, d)
        cli.listar("qualquer")
        cli.listar("qualquer")
        assert g.tokens_pedidos == 1                                       # o token de acesso vale por 1 hora
        assert json.loads((Path(d) / "tok.json").read_text())["refresh_token"] == "RT1"
        assert _cli(g, d)._refresh == "RT1"                               # no próximo início usa o mais novo


def test_estado_vai_e_volta_da_nuvem(monkeypatch):
    g = FakeGraph()
    monkeypatch.setattr(onedrive, "pasta_estado", lambda: "KN/Estado")
    with tempfile.TemporaryDirectory() as d:
        cli = _cli(g, d)
        cli.enviar("KN/Estado/ocorrencias.json", b'[{"id": 1}]')
        pasta = Path(d) / "dados"
        assert onedrive.puxar_estado(cli, pasta) == {"ocorrencias.json": "baixado"}
        assert json.loads((pasta / "ocorrencias.json").read_text()) == [{"id": 1}]
        (pasta / "ocorrencias.json").write_text("[]")                      # arquivo local mais novo que o da nuvem
        time.sleep(0.01)
        assert onedrive.puxar_estado(cli, pasta) == {}


def test_token_recusado_explica_o_que_fazer():
    class Recusa(FakeGraph):
        def post(self, *a, **k):
            return Resp(400, {"error_description": "AADSTS70008: expirou"})
    with tempfile.TemporaryDirectory() as d:
        try:
            _cli(Recusa(), d).listar("x")
            assert False
        except onedrive.ErroOneDrive as e:
            assert "onedrive_autorizar" in str(e)
