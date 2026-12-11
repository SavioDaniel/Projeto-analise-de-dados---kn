import json

import pytest

from src import auth, config

FORTE = "Boa#Entrega-7391x"          # senha só de teste (as senhas de verdade nunca ficam em arquivo nenhum)


def test_regras_da_senha():
    assert auth.problemas_da_senha(FORTE, "savio") == []
    assert auth.problemas_da_senha("Ab@123", "savio") == []            # 6 caracteres, 1 maiúscula, 1 especial: basta
    fracas = {"Ab@12": 1, "abcdef@1": 1, "Abcdefg1": 1, "abcdef": 2, "Ab @1234": 1, "Savio@1234": 1}
    for s, minimo in fracas.items():
        assert len(auth.problemas_da_senha(s, "savio")) >= minimo, s
    assert any("nome do usuário" in x for x in auth.problemas_da_senha("Savio#Entrega7391x", "savio"))


def test_senha_gerada_sempre_passa_nas_regras():
    for _ in range(30):
        assert auth.problemas_da_senha(auth.gerar_senha(), "savio") == []


def test_senha_nunca_e_gravada_em_texto():
    auth.definir_senha("savio", FORTE, "admin")
    arquivo = config.ARQ_USUARIOS.read_text(encoding="utf-8")
    assert FORTE not in arquivo and json.loads(arquivo)["savio"]["iter"] == auth.ITERACOES
    assert auth.verificar("savio", FORTE) and not auth.verificar("savio", "errada") and not auth.verificar("ninguem", FORTE)


def test_recusa_senha_fraca_e_nome_invalido():
    with pytest.raises(auth.SenhaFraca):
        auth.definir_senha("savio", "senha123")
    for nome in ("ab", "Nome Com Espaço", "../etc", "x" * 70):
        with pytest.raises(ValueError):
            auth.definir_senha(nome, FORTE)


def test_so_administrador_cadastra_e_remove():
    auth.definir_senha("savio", FORTE, "admin")
    auth.cadastrar("savio", "Joana.Silva", "Outra#Rota-4821qz")
    assert auth.perfil("joana.silva") == "usuario" and auth.verificar("joana.silva", "Outra#Rota-4821qz")
    with pytest.raises(PermissionError):
        auth.cadastrar("joana.silva", "mario", FORTE + "z")
    with pytest.raises(ValueError):
        auth.cadastrar("savio", "joana.silva", FORTE)                       # já existe
    with pytest.raises(auth.SenhaFraca):
        auth.cadastrar("savio", "mario", "123456")
    with pytest.raises(PermissionError):
        auth.remover("joana.silva", "savio")
    with pytest.raises(ValueError):
        auth.remover("savio", "savio")                                      # nem a si mesmo
    auth.remover("savio", "joana.silva")
    assert [u["usuario"] for u in auth.listar()] == ["savio"]


def test_sempre_sobra_um_administrador():
    auth.definir_senha("savio", FORTE, "admin")
    auth.cadastrar("savio", "outro.admin", "Outra#Rota-4821qz", "admin")
    auth.remover("outro.admin", "savio")
    with pytest.raises(ValueError):
        auth.remover("outro.admin", "outro.admin")


def test_trocar_a_propria_senha_exige_a_atual_e_senha_forte():
    auth.definir_senha("savio", FORTE, "admin")
    with pytest.raises(ValueError):
        auth.trocar_propria_senha("savio", "errada", "Nova#Rota-5731Qqz")
    with pytest.raises(auth.SenhaFraca):
        auth.trocar_propria_senha("savio", FORTE, "fraca")
    auth.trocar_propria_senha("savio", FORTE, "Nova#Rota-5731Qqz")
    assert auth.verificar("savio", "Nova#Rota-5731Qqz") and not auth.verificar("savio", FORTE)


def test_bloqueia_depois_de_5_erros_mesmo_com_a_senha_certa():
    auth.definir_senha("savio", FORTE, "admin")
    for _ in range(auth.MAX_ERROS):
        assert not auth.verificar("savio", "errada")
    assert auth.bloqueado("savio") > 0
    assert not auth.verificar("savio", FORTE)                               # bloqueado: nem a certa entra


def test_hash_da_versao_antiga_continua_valendo():
    import os
    sal = os.urandom(16)
    config.ARQ_USUARIOS.write_text(json.dumps({"velho": {"sal": sal.hex(), "hash": auth._hash(FORTE, sal, 200_000)}}))
    assert auth.verificar("velho", FORTE)


def test_administrador_inicial_vem_dos_secrets_so_com_hash(monkeypatch):
    sal = "ab" * 16
    monkeypatch.setenv("ADMIN_USUARIO", "savio")
    monkeypatch.setenv("ADMIN_SAL", sal)
    monkeypatch.setenv("ADMIN_HASH", auth._hash(FORTE, bytes.fromhex(sal), auth.ITERACOES))
    assert auth.iniciar_do_segredo() is True
    assert auth.verificar("savio", FORTE) and auth.perfil("savio") == "admin"
    assert auth.iniciar_do_segredo() is False                               # já existe: não recria
