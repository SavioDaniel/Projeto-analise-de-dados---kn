"""OneDrive pelo Microsoft Graph (conta pessoal ou de trabalho/escola), sem biblioteca extra: só `requests`.

Duas pastas dentro do SEU OneDrive:
  Planilhas  KN TrackView/Planilhas/<Ano>/<Mês>/arquivo.xlsx   (você só coloca a planilha lá; o painel baixa)
  Estado     KN TrackView/Estado/*.json                         (o painel guarda ocorrências, ordens, andamento, usuários...)

A autorização é feita UMA vez com scripts/onedrive_autorizar.py (login da Microsoft no navegador, com a sua senha e seu 2º fator;
o painel nunca vê a senha). O que fica guardado é um token de renovação, nos Secrets da hospedagem, nunca no código.
"""
import json
import os
import threading
import time
from pathlib import Path
from urllib.parse import quote

from . import config, estado

GRAPH = "https://graph.microsoft.com/v1.0"
LOGIN = "https://login.microsoftonline.com"
ESCOPOS = "Files.ReadWrite offline_access"
ESTADO_ARQUIVOS = ["ocorrencias.json", "entregas_ok.json", "ordens.json", "andamento.json", "alertas_enviados.json",
                   "usuarios.json", "status_notas.json", "locais.json", "cidades_cache.json"]


class ErroOneDrive(RuntimeError):
    pass


def _caminho(p: str) -> str:
    return "/".join(quote(x) for x in p.strip("/").split("/") if x)


class OneDrive:
    def __init__(self, client_id: str, refresh_token: str, tenant: str = "common", http=None, arq_token: Path | None = None):
        import requests
        self.client_id, self.tenant = client_id, tenant or "common"
        self.http = http or requests.Session()
        self.arq_token = arq_token
        self._refresh = refresh_token
        try:   # o token renovado mais recente (guardado em disco) vale mais que o dos Secrets
            self._refresh = json.loads(Path(arq_token).read_text(encoding="utf-8")).get("refresh_token") or refresh_token
        except Exception:
            pass
        self._acesso, self._vence = "", 0.0
        self._trava = threading.RLock()

    # ---------------------------------------------------------------- acesso
    def _token(self) -> str:
        with self._trava:
            if self._acesso and time.time() < self._vence - 60:
                return self._acesso
            r = self.http.post(f"{LOGIN}/{self.tenant}/oauth2/v2.0/token", timeout=20, data={
                "client_id": self.client_id, "grant_type": "refresh_token", "refresh_token": self._refresh, "scope": ESCOPOS})
            if r.status_code != 200:
                try:
                    msg = r.json().get("error_description", "")
                except Exception:
                    msg = ""
                raise ErroOneDrive("A Microsoft recusou o acesso (refaça a autorização com scripts/onedrive_autorizar.py). "
                                   + msg.split("\r")[0][:160])
            d = r.json()
            self._acesso, self._vence = d["access_token"], time.time() + int(d.get("expires_in", 3600))
            if d.get("refresh_token") and d["refresh_token"] != self._refresh:
                self._refresh = d["refresh_token"]
                if self.arq_token:
                    try:
                        Path(self.arq_token).parent.mkdir(parents=True, exist_ok=True)
                        Path(self.arq_token).write_text(json.dumps({"refresh_token": self._refresh}), encoding="utf-8")
                    except OSError:
                        pass
            return self._acesso

    def _pedir(self, metodo: str, url: str, **kw):
        r = getattr(self.http, metodo)(url, headers={"Authorization": f"Bearer {self._token()}", **kw.pop("headers", {})},
                                       timeout=kw.pop("timeout", 30), **kw)
        if r.status_code == 429:                       # a Microsoft pediu para esperar
            time.sleep(min(int(r.headers.get("Retry-After", 2)), 10))
            r = getattr(self.http, metodo)(url, headers={"Authorization": f"Bearer {self._token()}"}, timeout=30, **kw)
        return r

    # ---------------------------------------------------------------- pastas e arquivos
    def listar(self, pasta: str) -> list | None:
        """Itens de uma pasta (None se a pasta não existe)."""
        url = f"{GRAPH}/me/drive/root:/{_caminho(pasta)}:/children?$top=200&$select=id,name,size,folder,file,lastModifiedDateTime"
        itens = []
        while url:
            r = self._pedir("get", url)
            if r.status_code == 404:
                return None
            if r.status_code != 200:
                raise ErroOneDrive(f"Não consegui listar “{pasta}” (erro {r.status_code}).")
            d = r.json()
            itens += d.get("value", [])
            url = d.get("@odata.nextLink")
        return itens

    def baixar(self, item_id: str) -> bytes:
        r = self._pedir("get", f"{GRAPH}/me/drive/items/{item_id}/content", timeout=120)
        if r.status_code != 200:
            raise ErroOneDrive(f"Não consegui baixar o arquivo (erro {r.status_code}).")
        return r.content

    def ler(self, caminho: str) -> tuple | None:
        """(bytes, data de modificação) de um arquivo pelo caminho, ou None se não existe."""
        m = self._pedir("get", f"{GRAPH}/me/drive/root:/{_caminho(caminho)}")
        if m.status_code == 404:
            return None
        if m.status_code != 200:
            raise ErroOneDrive(f"Não consegui ler “{caminho}” (erro {m.status_code}).")
        meta = m.json()
        return self.baixar(meta["id"]), meta.get("lastModifiedDateTime", "")

    def enviar(self, caminho: str, conteudo: bytes) -> None:
        """Cria ou troca um arquivo (até 4 MB); cria as pastas que faltarem."""
        r = self._pedir("put", f"{GRAPH}/me/drive/root:/{_caminho(caminho)}:/content", data=conteudo,
                        headers={"Content-Type": "application/octet-stream"}, timeout=60)
        if r.status_code not in (200, 201):
            raise ErroOneDrive(f"Não consegui salvar “{caminho}” (erro {r.status_code}).")


# ======================================================================= uso pelo painel
_NUVEM = {"cli": None, "tentou": False, "erro": "", "ultima_sync": 0.0, "resumo": {}}
_LOCK = threading.RLock()
_FILA: set = set()


def configurado() -> bool:
    return bool(config.segredo("ONEDRIVE_CLIENT_ID") and config.segredo("ONEDRIVE_REFRESH_TOKEN"))


def cliente() -> OneDrive | None:
    with _LOCK:
        if _NUVEM["cli"] is None and configurado():
            _NUVEM["cli"] = OneDrive(config.segredo("ONEDRIVE_CLIENT_ID"), config.segredo("ONEDRIVE_REFRESH_TOKEN"),
                                     config.segredo("ONEDRIVE_TENANT", "common"), arq_token=config.ARQ_NUVEM_TOKEN)
        return _NUVEM["cli"]


def pasta_planilhas() -> str:
    return config.segredo("ONEDRIVE_PASTA_PLANILHAS", config.ONEDRIVE_PASTA_PLANILHAS)


def pasta_estado() -> str:
    return config.segredo("ONEDRIVE_PASTA_ESTADO", config.ONEDRIVE_PASTA_ESTADO)


def erro() -> str:
    return _NUVEM["erro"]


# ---------------------------------------------------------------- planilhas: OneDrive -> pasta local
def sincronizar_planilhas(forcar: bool = False, cli: OneDrive | None = None, destino: Path | None = None) -> dict:
    """Baixa para a pasta local as planilhas novas ou alteradas (últimos NUVEM_DIAS dias). No máximo 1 vez por 5 min."""
    cli = cli or cliente()
    destino = Path(destino or config.PASTA_NUVEM)
    if cli is None:
        return {}
    with _LOCK:
        if not forcar and time.time() - _NUVEM["ultima_sync"] < 300 and _NUVEM["resumo"]:
            return _NUVEM["resumo"]
        _NUVEM["ultima_sync"] = time.time()
    indice_arq = destino / ".indice.json"
    try:
        indice = json.loads(indice_arq.read_text(encoding="utf-8"))
    except Exception:
        indice = {}
    res = dict(baixados=0, atualizados_em=time.strftime("%H:%M:%S"), arquivos=0, ignorados_antigos=0, erro="", pasta=pasta_planilhas())
    corte = time.time() - config.NUVEM_DIAS * 86400
    try:
        raiz = cli.listar(pasta_planilhas())
        if raiz is None:
            raise ErroOneDrive(f"A pasta “{pasta_planilhas()}” não existe no seu OneDrive. Crie-a e coloque as planilhas (Ano > Mês) dentro.")
        fila = [(pasta_planilhas(), "", raiz, 0)]
        while fila:
            pasta, rel, itens, nivel = fila.pop()
            for it in itens:
                nome = it["name"]
                if "folder" in it and nivel < 3:
                    sub = cliente_listar_seguro(cli, f"{pasta}/{nome}")
                    fila.append((f"{pasta}/{nome}", f"{rel}/{nome}".strip("/"), sub, nivel + 1))
                elif "file" in it and nome.lower().endswith(config.EXTENSOES) and not nome.startswith("~$"):
                    modif = it.get("lastModifiedDateTime", "")
                    ts = _epoch(modif)
                    if ts < corte:
                        res["ignorados_antigos"] += 1
                        continue
                    res["arquivos"] += 1
                    local = destino / rel / nome
                    if indice.get(f"{rel}/{nome}") == modif and local.exists():
                        continue
                    local.parent.mkdir(parents=True, exist_ok=True)
                    local.write_bytes(cli.baixar(it["id"]))
                    os.utime(local, (ts, ts))          # a data do arquivo local = a do OneDrive (é ela que avisa o painel que mudou)
                    indice[f"{rel}/{nome}"] = modif
                    res["baixados"] += 1
        destino.mkdir(parents=True, exist_ok=True)
        indice_arq.write_text(json.dumps(indice, indent=1), encoding="utf-8")
        _NUVEM["erro"] = ""
    except Exception as e:
        res["erro"] = _NUVEM["erro"] = str(e)
    with _LOCK:
        _NUVEM["resumo"] = res
    return res


def cliente_listar_seguro(cli, pasta):
    return cli.listar(pasta) or []


def _epoch(txt: str) -> float:
    from datetime import datetime, timezone
    try:
        return datetime.fromisoformat(txt.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
    except Exception:
        return time.time()


# ---------------------------------------------------------------- estado: local <-> OneDrive
def puxar_estado(cli: OneDrive | None = None, pasta_dados: Path | None = None) -> dict:
    """Ao ligar o painel: traz do OneDrive os arquivos de estado que forem mais novos que os locais."""
    cli = cli or cliente()
    pasta_dados = Path(pasta_dados or config.PASTA_DADOS)
    out = {}
    if cli is None:
        return out
    for nome in ESTADO_ARQUIVOS:
        try:
            r = cli.ler(f"{pasta_estado()}/{nome}")
            if r is None:
                continue
            dados, modif = r
            local = pasta_dados / nome
            if local.exists() and local.stat().st_mtime >= _epoch(modif):
                continue
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(dados)
            out[nome] = "baixado"
        except Exception as e:
            out[nome] = f"erro: {e}"
            _NUVEM["erro"] = str(e)
    return out


def _enviar_fila(cli: OneDrive) -> None:
    while True:
        time.sleep(3)
        with _LOCK:
            itens = list(_FILA)
            _FILA.clear()
        for p in itens:
            try:
                cli.enviar(f"{pasta_estado()}/{p.name}", Path(p).read_bytes())
            except Exception as e:
                _NUVEM["erro"] = str(e)


def _ao_gravar(caminho: Path) -> None:
    if caminho.name in ESTADO_ARQUIVOS:
        with _LOCK:
            _FILA.add(caminho)


def iniciar() -> bool:
    """Liga a nuvem uma vez por processo: traz o estado salvo e passa a enviar cada gravação. True se ligou."""
    with _LOCK:
        if _NUVEM["tentou"]:
            return _NUVEM["cli"] is not None
        _NUVEM["tentou"] = True
    cli = cliente()
    if cli is None:
        return False
    try:
        puxar_estado(cli)
    except Exception as e:
        _NUVEM["erro"] = str(e)
    estado.ao_gravar(_ao_gravar)
    threading.Thread(target=_enviar_fila, args=(cli,), name="kn-nuvem", daemon=True).start()
    return True
