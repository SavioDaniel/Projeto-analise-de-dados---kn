"""Usuários e senhas do KN TrackView.

* A senha nunca é guardada: só o hash PBKDF2-SHA256 (com sal aleatório) em data/usuarios.json.
* Senha mínima (6 caracteres, 1 maiúscula, 1 caractere especial) é obrigatória para qualquer usuário novo ou senha trocada (ver `problemas_da_senha`).
* Perfis: "admin" cadastra e remove usuários; "usuario" só usa o painel.
* Tentativas erradas bloqueiam o usuário (em qualquer navegador) por alguns minutos.
"""
import hashlib
import hmac
import json
import os
import re
import threading
import time

from . import config, estado, tempo

ITERACOES = 600_000          # recomendação atual da OWASP para PBKDF2-SHA256
_ITER_ANTIGA = 200_000       # hashes criados na versão anterior continuam valendo
PERFIS = ("admin", "usuario")
MIN_SENHA, MAX_SENHA = 6, 128
RE_USUARIO = re.compile(r"^[a-z0-9][a-z0-9._@-]{2,63}$")
MAX_ERROS, BLOQUEIO_S = 5, 300
_TRAVA = threading.RLock()
_FALHAS: dict = {}           # usuário -> horários das últimas tentativas erradas

class SenhaFraca(ValueError):
    def __init__(self, problemas):
        self.problemas = list(problemas)
        super().__init__("; ".join(self.problemas))


def problemas_da_senha(senha: str, usuario: str = "") -> list:
    """Lista do que falta para a senha ser aceita (vazia = senha aceita).
    Regras atuais: mínimo de MIN_SENHA caracteres, 1 letra maiúscula e 1 caractere especial; sem espaços e sem o nome do usuário."""
    p = []
    s = senha or ""
    if len(s) < MIN_SENHA:
        p.append(f"ter pelo menos {MIN_SENHA} caracteres")
    if len(s) > MAX_SENHA:
        p.append(f"ter no máximo {MAX_SENHA} caracteres")
    if not re.search(r"[A-Z]", s):
        p.append("ter uma letra maiúscula")
    if not re.search(r"[^\w\s]|_", s):
        p.append("ter um caractere especial (ex.: @ # ! %)")
    if re.search(r"\s", s):
        p.append("não ter espaços")
    nome = (usuario or "").strip().lower().split("@")[0]
    if len(nome) >= 3 and nome in s.lower():
        p.append("não conter o nome do usuário")
    return p


def _hash(senha: str, sal: bytes, iteracoes: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, iteracoes).hex()


def _carregar() -> dict:
    try:
        return json.loads(config.ARQ_USUARIOS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gravar(dados: dict) -> None:
    estado.gravar(config.ARQ_USUARIOS, json.dumps(dados, indent=2, ensure_ascii=False))


def nome_valido(usuario: str) -> bool:
    return bool(RE_USUARIO.match((usuario or "").strip().lower()))


def definir_senha(usuario: str, senha: str, perfil: str | None = None, criado_por: str | None = None) -> None:
    """Cria o usuário ou troca a senha dele. Recusa senha fraca (SenhaFraca) e nome inválido (ValueError)."""
    usuario = usuario.strip().lower()
    if not nome_valido(usuario):
        raise ValueError("Usuário inválido: use de 3 a 64 caracteres (letras minúsculas, números, . _ - @).")
    if problemas := problemas_da_senha(senha, usuario):
        raise SenhaFraca(problemas)
    with _TRAVA:
        dados = _carregar()
        antigo = dados.get(usuario, {})
        sal = os.urandom(16)
        dados[usuario] = {"sal": sal.hex(), "hash": _hash(senha, sal, ITERACOES), "iter": ITERACOES,
                          "perfil": perfil if perfil in PERFIS else antigo.get("perfil", "usuario"),
                          "criado_em": antigo.get("criado_em") or tempo.agora().strftime("%Y-%m-%d %H:%M"),
                          "criado_por": antigo.get("criado_por") or criado_por or ""}
        _gravar(dados)
    _FALHAS.pop(usuario, None)


def iniciar_do_segredo() -> bool:
    """Se ainda não existe nenhum usuário (servidor novo), cria o administrador a partir dos Secrets
    (ADMIN_USUARIO, ADMIN_SAL, ADMIN_HASH). A senha em si nunca vai para os Secrets, só o hash."""
    with _TRAVA:
        if _carregar():
            return False
        nome, sal, h = (config.segredo(k) for k in ("ADMIN_USUARIO", "ADMIN_SAL", "ADMIN_HASH"))
        if not (nome and sal and h):
            return False
        _gravar({nome.lower(): {"sal": sal, "hash": h, "iter": int(config.segredo("ADMIN_ITER", str(ITERACOES))),
                                "perfil": "admin", "criado_em": tempo.agora().strftime("%Y-%m-%d %H:%M"), "criado_por": "segredo"}})
        return True


def bloqueado(usuario: str) -> int:
    """Segundos que faltam para o usuário poder tentar de novo (0 = liberado)."""
    agora = time.time()
    tent = [t for t in _FALHAS.get((usuario or "").strip().lower(), []) if agora - t < BLOQUEIO_S]
    return int(BLOQUEIO_S - (agora - tent[0])) + 1 if len(tent) >= MAX_ERROS else 0


def verificar(usuario: str, senha: str) -> bool:
    usuario = (usuario or "").strip().lower()
    if bloqueado(usuario):
        return False
    u = _carregar().get(usuario)
    sal = bytes.fromhex(u["sal"]) if u else b"\0" * 16   # gasta o mesmo tempo mesmo se o usuário não existe
    it = int(u.get("iter", _ITER_ANTIGA)) if u else ITERACOES
    ok = bool(u) and hmac.compare_digest(_hash(senha or "", sal, it), u["hash"])
    agora = time.time()
    if ok:
        _FALHAS.pop(usuario, None)
    else:
        _FALHAS[usuario] = [t for t in _FALHAS.get(usuario, []) if agora - t < BLOQUEIO_S] + [agora]
    return ok


def perfil(usuario: str) -> str:
    return _carregar().get((usuario or "").strip().lower(), {}).get("perfil", "usuario")


def listar() -> list:
    return [{"usuario": k, "perfil": v.get("perfil", "usuario"), "criado_em": v.get("criado_em", ""),
             "criado_por": v.get("criado_por", "")} for k, v in sorted(_carregar().items())]


def cadastrar(admin: str, usuario: str, senha: str, perfil_novo: str = "usuario") -> None:
    """Só um administrador cadastra. Levanta PermissionError, ValueError (nome/duplicado) ou SenhaFraca."""
    if perfil(admin) != "admin":
        raise PermissionError("Só administradores podem cadastrar usuários.")
    usuario = usuario.strip().lower()
    if usuario in _carregar():
        raise ValueError("Já existe um usuário com este nome.")
    definir_senha(usuario, senha, perfil_novo, criado_por=admin)


def redefinir(admin: str, usuario: str, senha: str) -> None:
    if perfil(admin) != "admin":
        raise PermissionError("Só administradores podem redefinir senhas.")
    if usuario.strip().lower() not in _carregar():
        raise ValueError("Usuário não encontrado.")
    definir_senha(usuario, senha)


def trocar_propria_senha(usuario: str, atual: str, nova: str) -> None:
    if not verificar(usuario, atual):
        raise ValueError("A senha atual não confere.")
    if nova == atual:
        raise ValueError("A nova senha precisa ser diferente da atual.")
    definir_senha(usuario, nova)


def remover(admin: str, usuario: str) -> None:
    if perfil(admin) != "admin":
        raise PermissionError("Só administradores podem remover usuários.")
    usuario = usuario.strip().lower()
    with _TRAVA:
        dados = _carregar()
        if usuario == admin.strip().lower():
            raise ValueError("Você não pode remover o próprio usuário.")
        if usuario not in dados:
            raise ValueError("Usuário não encontrado.")
        if dados[usuario].get("perfil") == "admin" and sum(1 for v in dados.values() if v.get("perfil") == "admin") <= 1:
            raise ValueError("Precisa sobrar pelo menos um administrador.")
        dados.pop(usuario)
        _gravar(dados)


def gerar_senha(tamanho: int = 16) -> str:
    """Sugestão de senha forte (aleatória, passa em todas as regras)."""
    import secrets
    import string
    sim = "@#$%&*!?-_+="
    while True:
        s = [secrets.choice(string.ascii_lowercase), secrets.choice(string.ascii_uppercase), secrets.choice(string.digits),
             secrets.choice(sim)] + [secrets.choice(string.ascii_letters + string.digits + sim) for _ in range(tamanho - 4)]
        secrets.SystemRandom().shuffle(s)
        senha = "".join(s)
        if not problemas_da_senha(senha):
            return senha
