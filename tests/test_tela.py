from src import tela


def test_detecta_aparelhos_pelo_user_agent():
    iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1"
    ipad = "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1"
    tablet_android = "Mozilla/5.0 (Linux; Android 13; SM-X700) AppleWebKit/537.36 Chrome/120 Safari/537.36"
    celular_android = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"
    samsung_tv = "Mozilla/5.0 (SMART-TV; Linux; Tizen 6.0) AppleWebKit/537.36 Chrome/94 TV Safari/537.36"
    lg_tv = "Mozilla/5.0 (Web0S; Linux/SmartTV) AppleWebKit/537.36 Chrome/79 Safari/537.36"
    fire_tv = "Mozilla/5.0 (Linux; Android 9; AFTMM Build/PS7233) AppleWebKit/537.36 Chrome/98 Mobile Safari/537.36"
    pc = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
    assert [tela.detectar_por_user_agent(u) for u in (iphone, ipad, tablet_android, celular_android, samsung_tv, lg_tv, fire_tv, pc)] == \
        ["Celular", "Tablet", "Tablet", "Celular", "TV", "TV", "TV", "Computador"]


def test_css_tem_chaves_balanceadas_e_esconde_o_aviso_de_enter():
    css = tela.css_global()
    assert css.count("{") == css.count("}") and 'InputInstructions' in css and "kn-aviso 4s" in css
    assert tela.css_modo("Computador") == "" and "font-size:125%" in tela.css_modo("TV")
