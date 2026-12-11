"""Cria um usuário (ou troca a senha) pelo terminal, sempre com as regras de senha do painel (6+ caracteres, 1 maiúscula, 1 caractere especial).

Uso:   python scripts/gerar_usuario.py savio --admin
       python scripts/gerar_usuario.py savio --admin --segredo     (também imprime o trecho para os Secrets da nuvem)

Se o terminal não deixar digitar a senha escondida, use --visivel: a senha aparece na tela enquanto você digita
(só no seu computador) e é pedida uma vez. Só o hash é gravado.
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import auth, config  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
usuario = args[0] if args else input("Usuário: ")
if "--visivel" in sys.argv:
    senha = input("Nova senha (aparece na tela): ").strip("\r\n")
    if not senha:
        sys.exit("Você não digitou nenhuma senha.")
else:
    senha = getpass.getpass("Nova senha: ")
    if senha != getpass.getpass("Repita a senha: "):
        sys.exit("As senhas são diferentes. Se o terminal não deixa digitar, rode de novo com --visivel.")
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
