from src import ajuda


def test_busca_acha_a_resposta_certa_mesmo_sem_acento_e_com_frase():
    assert ajuda.buscar("como atualizar o status?")[0][0].startswith("Como atualizo o status")
    assert "simulador" in ajuda.buscar("simulador")[0][0].lower()
    assert "risco previsto" in ajuda.buscar("o que e risco previsto")[0][0].lower()
    assert ajuda.buscar("SENHA")[0][0].startswith("Qual a regra da senha")
    assert ajuda.buscar("notificacao")[0][0].startswith("Como ligo a notificação")


def test_busca_sem_resultado_ou_vazia():
    assert ajuda.buscar("") == [] and ajuda.buscar("como o") == [] and ajuda.buscar("xyzqwerty") == []


def test_toda_pergunta_do_faq_se_acha_pela_propria_pergunta():
    for q, _, _ in ajuda.FAQ:
        assert any(q == r[0] for r in ajuda.buscar(q, limite=3)), q
