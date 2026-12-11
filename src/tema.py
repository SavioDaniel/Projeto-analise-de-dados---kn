"""Visual do KN TrackView: cores, animações e pequenos componentes em HTML (cartões, régua do dia, avisos)."""
import html

from . import config, tempo

LARANJA, PETROLEO, VERDE, AMARELO, VERMELHO = "#FF6B1A", "#14A3B8", "#4FB286", "#E9D44C", "#E5534B"
COR_SITUACAO = {"cabe": VERDE, "apertado": AMARELO, "nao_cabe": VERMELHO, "entregue": PETROLEO, "descarregando": LARANJA,
                "sem_limite": "#7B8794"}


def css() -> str:
    return """<style>
:root{--kn-laranja:#FF6B1A;--kn-petroleo:#14A3B8;--kn-fundo:#061924;--kn-card:rgba(20,45,62,.62);--kn-borda:rgba(120,170,190,.22)}
@keyframes kn-subir{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
@keyframes kn-entrar{from{opacity:0;transform:translateX(-12px)}to{opacity:1;transform:none}}
@keyframes kn-pulso{0%{box-shadow:0 0 0 0 rgba(229,83,75,.55)}70%{box-shadow:0 0 0 12px rgba(229,83,75,0)}100%{box-shadow:0 0 0 0 rgba(229,83,75,0)}}
@keyframes kn-brilho{0%{background-position:-200% 0}100%{background-position:200% 0}}
@keyframes kn-flutuar{0%,100%{transform:translateY(0)}50%{transform:translateY(-6px)}}
@keyframes kn-fundo{0%{background-position:0% 50%}50%{background-position:100% 50%}100%{background-position:0% 50%}}
@keyframes kn-linha{from{width:0}to{width:54px}}

[data-testid="stAppViewContainer"]{background:radial-gradient(1200px 600px at 8% -10%,rgba(20,163,184,.16),transparent 60%),
 radial-gradient(900px 500px at 100% 0%,rgba(255,107,26,.10),transparent 55%),#061924;background-attachment:fixed}
[data-testid="stHeader"]{background:transparent}
.block-container{animation:kn-subir .45s ease both;padding-top:3.2rem}
h1,h2,h3{letter-spacing:-.01em}
[data-testid="stHeading"] h3::after,[data-testid="stHeading"] h2::after{content:"";display:block;height:3px;width:54px;margin-top:6px;border-radius:3px;
 background:linear-gradient(90deg,var(--kn-laranja),var(--kn-petroleo));animation:kn-linha .7s ease both}

/* barra lateral */
[data-testid="stSidebar"]{background:linear-gradient(180deg,#0a2535 0%,#071b29 100%);border-right:1px solid var(--kn-borda)}
[data-testid="stSidebar"] img{box-shadow:0 6px 18px rgba(0,0,0,.45);transition:transform .4s}
[data-testid="stSidebar"] img:hover{transform:rotate(-4deg) scale(1.05)}
[data-testid="stSidebar"] [role="radiogroup"]{gap:.3rem}
[data-testid="stSidebar"] [role="radiogroup"] label{background:rgba(255,255,255,.03);border:1px solid transparent;border-radius:10px;padding:.45rem .7rem;
 transition:all .2s ease;cursor:pointer;width:100%;display:flex}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:rgba(20,163,184,.14);border-color:rgba(20,163,184,.45);transform:translateX(3px)}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:linear-gradient(90deg,rgba(255,107,26,.28),rgba(255,107,26,.06));
 border-color:rgba(255,107,26,.6)}
[data-testid="stSidebar"] [role="radiogroup"] label>div:first-child{display:none}

/* cartões de indicador */
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.8rem;margin:.4rem 0 1.1rem}
.kpi{position:relative;overflow:hidden;background:var(--kn-card);backdrop-filter:blur(6px);border:1px solid var(--kn-borda);border-left:6px solid;
 border-radius:14px;padding:14px 18px;animation:kn-subir .55s ease both;transition:transform .25s ease,box-shadow .25s ease}
.kpi:nth-child(2){animation-delay:.06s}.kpi:nth-child(3){animation-delay:.12s}.kpi:nth-child(4){animation-delay:.18s}
.kpi:nth-child(5){animation-delay:.24s}.kpi:nth-child(6){animation-delay:.3s}
.kpi:hover{transform:translateY(-4px);box-shadow:0 12px 28px rgba(0,0,0,.4)}
.kpi::after{content:"";position:absolute;inset:0;background:linear-gradient(110deg,transparent 30%,rgba(255,255,255,.07) 50%,transparent 70%);
 background-size:200% 100%;animation:kn-brilho 5s linear infinite;pointer-events:none}
.kpi span{display:block;opacity:.78;font-size:.88rem}
.kpi b{display:block;font-size:clamp(1.5rem,2.1vw,2rem);line-height:1.25;font-variant-numeric:tabular-nums}
.kpi.vermelho{animation:kn-subir .55s ease both,kn-pulso 2.2s ease-out 1s infinite}

/* botões, abas, expansores */
.stButton>button,.stDownloadButton>button{border-radius:10px;transition:transform .15s ease,box-shadow .2s ease,background .2s;border:1px solid var(--kn-borda)}
.stButton>button:hover,.stDownloadButton>button:hover{transform:translateY(-2px);box-shadow:0 8px 20px rgba(0,0,0,.35);border-color:var(--kn-petroleo)}
.stButton>button:active{transform:scale(.97)}
.stButton>button[kind="primary"]{background:linear-gradient(135deg,#FF6B1A,#ff8b43);border:none;color:#fff;font-weight:700}
[data-baseweb="tab-list"]{gap:.3rem}
[data-baseweb="tab"]{border-radius:10px 10px 0 0;transition:background .2s}
[data-baseweb="tab"]:hover{background:rgba(20,163,184,.12)}
[data-baseweb="tab-highlight"]{background:linear-gradient(90deg,var(--kn-laranja),var(--kn-petroleo)) !important;height:3px !important}
[data-testid="stExpander"]{background:var(--kn-card);border:1px solid var(--kn-borda) !important;border-radius:14px !important;
 transition:border-color .25s,box-shadow .25s;animation:kn-entrar .4s ease both}
[data-testid="stExpander"]:hover{border-color:rgba(20,163,184,.6) !important;box-shadow:0 8px 24px rgba(0,0,0,.28)}
[data-testid="stExpander"] details[open]>div{animation:kn-subir .3s ease both}
[data-testid="stVerticalBlockBorderWrapper"]{border-radius:14px}
[data-testid="stProgress"] div[role="progressbar"]>div{background:linear-gradient(90deg,#14A3B8,#4FB286,#14A3B8);background-size:200% 100%;animation:kn-brilho 3s linear infinite}
[data-testid="stAlert"]{border-radius:12px;animation:kn-entrar .35s ease both}

/* etiquetas */
.chip{display:inline-block;padding:2px 10px;margin:0 6px 4px 0;border-radius:999px;font-size:.76rem;font-weight:600;border:1px solid;
 background:rgba(255,255,255,.04);white-space:nowrap}
.chip.vermelho{color:#ff8d86;border-color:#E5534B;animation:kn-pulso 2.2s ease-out infinite}
.chip.laranja{color:#ffbf6b;border-color:#F2A33A}.chip.amarelo{color:#f1e27a;border-color:#E9D44C}
.chip.verde{color:#7fd6ad;border-color:#4FB286}.chip.azul{color:#6fd3e3;border-color:#14A3B8}.chip.cinza{color:#aab8c2;border-color:#5b6b76}
.chip.rosa{color:#f08cc4;border-color:#D94F9B}

/* aviso de horário de recebimento (topo da página) */
.kn-alerta{display:flex;gap:14px;align-items:flex-start;margin:.35rem 0;padding:12px 16px;border-radius:14px;border:1px solid;
 border-left-width:6px;background:rgba(20,35,48,.85);animation:kn-entrar .45s ease both}
.kn-alerta .ic{font-size:1.5rem;line-height:1;animation:kn-flutuar 1.6s ease-in-out infinite}
.kn-alerta b{display:block}.kn-alerta span{opacity:.85;font-size:.9rem}
.kn-alerta.t1{border-color:#F2A33A}.kn-alerta.t2{border-color:#E5534B;animation:kn-entrar .45s ease both,kn-pulso 2s ease-out infinite}
.kn-alerta.perdido{border-color:#7B8794;opacity:.9}

/* régua do dia (horário de recebimento) */
.reg{margin:.4rem 0 .9rem;padding:10px 12px;border:1px solid var(--kn-borda);border-radius:12px;background:rgba(6,25,36,.55)}
.reg-topo{position:relative;height:18px;margin-left:190px;font-size:.7rem;opacity:.7}
.reg-topo i{position:absolute;transform:translateX(-50%);font-style:normal}
.reg-l{display:flex;align-items:center;gap:8px;margin:5px 0}
.reg-n{width:182px;flex:none;font-size:.8rem;line-height:1.15;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.reg-n small{display:block;opacity:.65;font-size:.7rem}
.reg-b{position:relative;flex:1;height:22px;border-radius:8px;background:repeating-linear-gradient(90deg,rgba(255,255,255,.05) 0 1px,transparent 1px 8.333%)}
.reg-b .seg{position:absolute;top:3px;height:16px;border-radius:6px;transform-origin:left;animation:kn-barra .8s ease both;min-width:6px}
.reg-b .lim{position:absolute;top:-2px;bottom:-2px;width:3px;border-radius:2px;background:#E5534B;box-shadow:0 0 8px #E5534B}
.reg-b .lim::after{content:"⚑";position:absolute;top:-13px;left:-5px;font-size:.7rem;color:#E5534B}
.reg-b .agora{position:absolute;top:-4px;bottom:-4px;width:2px;background:#FF6B1A}
@keyframes kn-barra{from{transform:scaleX(0)}to{transform:scaleX(1)}}

/* tela pequena */
@media (max-width:640px){.reg-n{width:96px}.reg-topo{margin-left:104px}.kpi b{font-size:1.5rem}}
@media (prefers-reduced-motion:reduce){*{animation:none !important;transition:none !important}}
</style>"""


def chip(texto: str, cor: str = "azul") -> str:
    return f'<span class="chip {cor}">{html.escape(str(texto))}</span>'


def cartoes_html(itens) -> str:
    """itens = (nome, valor, cor[, classe extra])."""
    partes = []
    for it in itens:
        n, v, c = it[:3]
        extra = f" {it[3]}" if len(it) > 3 else ""
        partes.append(f'<div class="kpi{extra}" style="border-left-color:{c}"><span>{html.escape(str(n))}</span><b>{v}</b></div>')
    return f'<div class="kpi-grid">{"".join(partes)}</div>'


def alerta_html(a: dict, titulo: str, texto: str) -> str:
    t = a["tipo"]
    icone = {1: "🟠", 2: "🚨", "perdido": "⛔"}[t]
    return (f'<div class="kn-alerta t{t}"><div class="ic">{icone}</div><div><b>{html.escape(titulo)}</b>'
            f'<span>{html.escape(texto)}</span></div></div>')


def regua_html(linhas: list, agora_min: float | None, saida_min: float, mostrar_agora: bool = True) -> str:
    """Régua do dia: uma barra por entrega (chegada -> saída), com a bandeira do limite de recebimento e a linha do 'agora'."""
    if not linhas:
        return ""
    ini = int(min([saida_min] + [x["eta"] for x in linhas]) // 60) * 60
    fim = int(max([x["saida"] for x in linhas] + [x["limite"] for x in linhas if x["limite"] is not None] + [ini + 360]) // 60 + 1) * 60
    span = max(fim - ini, 60)

    def pos(m):
        return max(0.0, min(100.0, 100 * (m - ini) / span))

    marcas = "".join(f'<i style="left:{pos(h * 60):.1f}%">{h % 24:02d}h</i>' for h in range(ini // 60, fim // 60 + 1)
                     if (h - ini // 60) % max(1, span // 360) == 0)
    corpo = []
    for x in linhas:
        cor = COR_SITUACAO.get(x["situacao"], "#7B8794")
        seg = (f'<div class="seg" style="left:{pos(x["eta"]):.2f}%;width:{max(0.8, pos(x["saida"]) - pos(x["eta"])):.2f}%;'
               f'background:linear-gradient(90deg,{cor},{cor}cc);animation-delay:{x["ordem"] * .08:.2f}s" '
               f'title="Chega {tempo.hhmm(x["eta"])} · sai {tempo.hhmm(x["saida"])}"></div>')
        lim = f'<div class="lim" style="left:{pos(x["limite"]):.2f}%" title="Recebe NF até {tempo.hhmm(x["limite"])}"></div>' if x["limite"] is not None else ""
        agora = f'<div class="agora" style="left:{pos(agora_min):.2f}%"></div>' if mostrar_agora and agora_min is not None and ini <= agora_min <= fim else ""
        folga = "" if x["folga"] is None else (f" · {x['folga']:+.0f} min" if x["situacao"] not in ("entregue",) else "")
        corpo.append(f'<div class="reg-l"><div class="reg-n">{x["ordem"]}. {html.escape(str(x["cliente"]))[:28]}'
                     f'<small>chega {tempo.hhmm(x["eta"])} · limite {tempo.hhmm(x["limite"])}{folga}</small></div>'
                     f'<div class="reg-b">{seg}{lim}{agora}</div></div>')
    return f'<div class="reg"><div class="reg-topo">{marcas}</div>{"".join(corpo)}</div>'
