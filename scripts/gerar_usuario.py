"""Cria um usuário (ou troca a senha) pelo terminal, sempre com as regras de senha do painel (6+ caracteres, 1 maiúscula, 1 caractere especial).

Uso:   python scripts/gerar_usuario.py savio --admin
       python scripts/gerar_usuario.py savio --admin --segredo     (também imprime o trecho para os Secrets da nuvem)

A senha é digitada escondida e só o hash é gravado. Nada é mostrado na tela além do hash (no modo --segredo).
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import auth, config  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
usuario = args[0] if args else input("Usuário: ")
senha = getpass.getpass("Nova senha: ")
if senha != getpass.getpass("Repita a senha: "):
    sys.exit("As senhas são diferentes.")
try:
    auth.definir_senha(usuario, senha, "admin" if "--admin" in sys.argv else None)
except auth.SenhaFraca as e:
    sys.exit("Senha fraca. Ela precisa: " + "; ".join(e.problemas) + ".")
except ValueError as e:
    sys.exit(str(e))
print(f"Usuário '{usuario}' salvo em data/usuarios.json")
if "--segredo" in sys.argv:
    u = auth._carregar()[usuario.strip().lower()]
    print("\nCole isto nos Secrets do Streamlit (só o hash, nunca a senha):")
    print(f'ADMIN_USUARIO = "{usuario.strip().lower()}"\nADMIN_SAL = "{u["sal"]}"\nADMIN_HASH = "{u["hash"]}"\nADMIN_ITER = "{u["iter"]}"')
