"""Clusters/redes e a regra de cargas críticas (risco de atraso).

Cada Load é um veículo e cada recebedor (CNPJ) é uma entrega. Os clusters vêm de data/referencias/CLuster_e_Redes.xlsx.

Regras que você definiu (Atacadão = cluster ATACADAO BB, Carrefour = CARREFOUR BB):
  1 entrega na rede = OK · 2 na mesma rede = AMARELO · rede + outro cliente = LARANJA ·
  3 ou mais entregas com uma rede = VERMELHO · Carrefour e Atacadão na mesma carga = VERMELHO
Regras acrescentadas a partir do estudo dos dados:
  BB     duas redes BB na mesma carga = LARANJA; três ou mais = VERMELHO
  ATENCAO carga com 3+ entregas que tem um cluster com histórico de ocorrência = AMARELO
  AGENDA  entrega sem agendamento em cluster que costuma agendar = AMARELO
  FRAC    5+ entregas ou 3+ cidades na mesma carga = AMARELO
  VOLUME  carga com volume alto (unidades) e 2+ entregas = AMARELO (LARANJA se tiver Atacadão/Carrefour)
  PRAZO   horário de recebimento das notas: "apertado" = AMARELO · "não dá tempo" = LARANJA (VERMELHO se perder por 60+ min)
Também calcula, só para carga com Atacadão/Carrefour, qual rede tem preferência na entrega pelo volume.
"""
import numpy as np
import pandas as pd

from . import config, horarios, referencias, tempo

NIVEIS = {0: ("OK", "🟢"), 1: ("Amarelo", "🟡"), 2: ("Laranja", "🟠"), 3: ("Vermelho", "🔴")}
CODIGOS = {"ATAC_CARR": "Atacadão / Carrefour na carga", "BB": "Mais de uma rede BB na carga",
           "ATENCAO": "Cluster com histórico de ocorrência", "AGENDA": "Sem agendamento onde costuma agendar",
           "FRAC": "Carga muito fracionada", "VOLUME": "Quantidade alta de caixas na carga",
           "PRAZO": "Horário de recebimento das notas"}


def rede_do_cluster(cluster) -> str | None:
    for rede, clusters in config.REDES.items():
        if cluster in clusters:
            return rede
    return None


def rede_do_nome(nome) -> str | None:
    """Atacadão/Carrefour a partir do NOME do recebedor (usa a planilha de clusters)."""
    return rede_do_cluster(referencias.cluster_do_nome(nome))


def e_bb(cluster) -> bool:
    return str(cluster).endswith(" BB")


def _com_cluster(notas: pd.DataFrame) -> pd.DataFrame:
    if "Cluster" in notas:
        return notas
    nomes = notas["Cliente"].astype(str)
    return notas.assign(Cluster=nomes.map({n: referencias.cluster_do_nome(n) for n in nomes.unique()}))


def _marcas(notas: pd.DataFrame) -> pd.DataFrame:
    notas = _com_cluster(notas)
    cnpj = notas["Cnpj"].fillna("").astype(str).str.strip() if "Cnpj" in notas else pd.Series("", index=notas.index)
    base = notas["Cliente"].astype(str) + "|" + notas["Local"].astype(str)
    oc = notas["Ocorrencia"].fillna("").astype(str) if "Ocorrencia" in notas else pd.Series("", index=notas.index)
    pb = notas["Status"].notna() if "Status" in notas else pd.Series(False, index=notas.index)
    out = notas.assign(parada=cnpj.where(cnpj != "", base), _oc=oc.str.len() > 0,
                       _pb=pb, _at=oc.str.contains("ATRASAD"))
    if "Resolvida" in out:
        vol = out["Volume"] if "Volume" in out else 0.0
        out = out.assign(_ok=out["Resolvida"].astype(bool), _vol_ok=pd.Series(vol, index=out.index).where(out["Resolvida"].astype(bool), 0.0))
    return out


def paradas(notas: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por (load, recebedor/CNPJ): as entregas de cada veículo."""
    t = _marcas(notas)
    aggs = dict(cliente=("Cliente", "first"), cidade=("Local", "first"), cluster=("Cluster", "first"),
                notas=("NF", "count"), ocorr=("_oc", "sum"), problema=("_pb", "sum"), atraso=("_at", "sum"))
    if "Agendamento" in t:
        aggs["agend"] = ("Agendamento", "first")
    for novo, src in (("loja", "Loja"), ("endereco", "Endereco"), ("bairro", "Bairro"), ("cep", "Cep"),
                      ("valor", "Valor"), ("peso", "Peso"), ("volume", "Volume"), ("pallets", "Pallets")):
        if src in t:
            aggs[novo] = (src, "sum" if novo in ("valor", "peso", "volume", "pallets") else "first")
    if "_ok" in t:
        aggs["resolvidas"] = ("_ok", "sum")
        aggs["volume_ok"] = ("_vol_ok", "sum")
    if "Restricao" in t:
        aggs["restricao"] = ("Restricao", lambda s: " | ".join(sorted({str(x).strip() for x in s if pd.notna(x) and str(x).strip() not in ("", "-")})))
    p = t.groupby(["Load", "parada"], as_index=False, sort=False).agg(**aggs)
    p["rede"] = p["cluster"].map(rede_do_cluster)
    if "agend" not in p:
        p["agend"] = "Com agendamento"
    for c in ("volume", "pallets"):
        if c not in p:
            p[c] = 0.0
    if "restricao" not in p:
        p["restricao"] = ""
    for c in ("resolvidas", "volume_ok"):
        if c not in p:
            p[c] = 0
    lim = [horarios.limite(r.cliente, r.cluster, r.restricao, getattr(r, "loja", "")) for r in p.itertuples()]
    p["limite"] = [x["min"] for x in lim]
    p["limite_origem"] = [x["origem"] for x in lim]
    return p


def estatisticas_clusters(notas: pd.DataFrame) -> pd.DataFrame:
    """Radar: como cada cluster se comportou no arquivo (ocorrências, atrasos, agendamento)."""
    t = _marcas(notas)
    g = t.groupby("Cluster").agg(notas=("NF", "count"), entregas=("parada", "nunique"), loads=("Load", "nunique"),
                                 ocorr=("_oc", "sum"), atraso=("_at", "sum"), problema=("_pb", "sum"),
                                 agenda=("Agendamento", lambda s: int((s == "Com agendamento").sum())) if "Agendamento" in t
                                 else ("NF", "count"))
    g["pct_ocorr"] = (100 * g["ocorr"] / g["notas"]).round(0)
    g["pct_atraso"] = (100 * g["atraso"] / g["notas"]).round(0)
    g["pct_agenda"] = (100 * g["agenda"] / g["notas"]).round(0)
    reais = g.index != referencias.SEM_CLUSTER
    g["atencao"] = reais & (g["notas"] >= config.ATENCAO_MIN_NOTAS) & (g["pct_ocorr"] >= config.ATENCAO_MIN_PCT)
    g["agenda_normal"] = reais & (g["pct_agenda"] >= config.AGENDA_NORMAL_PCT)
    comuns = t[t["_oc"]].groupby("Cluster")["Ocorrencia"].agg(lambda s: s.value_counts().index[0])
    g["top_ocorrencia"] = comuns.reindex(g.index).fillna("")
    return g.sort_values(["pct_ocorr", "notas"], ascending=False)


def _un(v) -> str:
    return f"{v:,.0f}".replace(",", ".") + " cx"


def preferencia(g: pd.DataFrame) -> tuple:
    """(rede preferencial, texto) só para carga que tem Atacadão ou Carrefour; senão ("", "").
    Preferência = a rede com mais volume (unidades) na carga: descarregar leva mais tempo e o recebimento é mais disputado.
    Se a outra rede fecha o recebimento antes, o texto avisa para conferir a ordem."""
    redes_ = g[g["rede"].notna()]
    if redes_.empty:
        return "", ""
    total = float(g["volume"].sum()) or 1.0
    por = redes_.groupby("rede").agg(vol=("volume", "sum"), lim=("limite", "min"), pal=("pallets", "sum"))
    por = por.sort_values(["vol", "lim"], ascending=[False, True], na_position="last")
    top, vol = por.index[0], float(por.iloc[0]["vol"])
    def lim(x):
        return f", recebe NF até {tempo.hhmm(x)}" if pd.notna(x) else ""
    pct = round(100 * vol / total)
    if len(por) == 2:
        out, vout = por.index[1], float(por.iloc[1]["vol"])
        txt = (f"{top} tem preferência na entrega: {_un(vol)} ({pct}% do volume da carga{lim(por.iloc[0]['lim'])}) "
               f"contra {_un(vout)} do {out}{lim(por.iloc[1]['lim'])}.")
        if pd.notna(por.iloc[1]["lim"]) and pd.notna(por.iloc[0]["lim"]) and por.iloc[1]["lim"] < por.iloc[0]["lim"]:
            txt += f" ⚠ {out} fecha o recebimento antes: confira se dá tempo de fazer {out} primeiro."
        return top, txt
    outros = g[g["rede"].isna()]
    maior = outros.sort_values("volume", ascending=False).iloc[0] if len(outros) else None
    if maior is not None and float(maior["volume"]) > vol:
        return "", (f"{top}: {_un(vol)} ({pct}% do volume da carga){lim(por.iloc[0]['lim'])}. "
                    f"O maior volume é de {maior['cliente']} ({_un(float(maior['volume']))}).")
    return top, f"{top} tem preferência na entrega: maior volume da carga, {_un(vol)} ({pct}% do total){lim(por.iloc[0]['lim'])}."


def prioridade_quantidade(g: pd.DataFrame) -> dict:
    """O cliente com mais caixas (coluna Quantidade) dentro da carga, seja qual for a rede.
    O texto só existe quando a carga tem 2+ entregas; avisa se outro cliente fecha o recebimento antes."""
    vazio = dict(prio_cliente="", prio_qtd=0.0, prio_pct=0, prio_rede="", prio_limite=np.nan, prio_texto="")
    if g.empty:
        return vazio
    total = float(g["volume"].sum())
    top = g.sort_values(["volume", "limite"], ascending=[False, True], na_position="last").iloc[0]
    qtd = float(top["volume"])
    pct = round(100 * qtd / total) if total else 0
    out = dict(prio_cliente=str(top["cliente"]), prio_qtd=qtd, prio_pct=pct, prio_limite=top["limite"],
               prio_rede=top["rede"] if pd.notna(top["rede"]) else "", prio_texto="")
    if len(g) < 2 or qtd <= 0:
        return out
    txt = f"{top['cliente']}: {_un(qtd)} ({pct}% das caixas da carga)"
    sem_limite = pd.isna(top["limite"])
    txt += ", sem horário de recebimento cadastrado" if sem_limite else f", recebe NF até {tempo.hhmm(top['limite'])}"
    txt += "."
    antes = g[(g["parada"] != top["parada"]) & g["limite"].notna() & (g["limite"] < top["limite"])] if not sem_limite else g.iloc[0:0]
    if len(antes):
        w = antes.sort_values("limite").iloc[0]
        txt += f" ⚠ {w['cliente']} ({_un(float(w['volume']))}) fecha o recebimento antes, às {tempo.hhmm(w['limite'])}: confira a ordem."
    out["prio_texto"] = txt
    return out


def avaliar_cargas(notas: pd.DataFrame, prazos: pd.DataFrame | None = None) -> pd.DataFrame:
    """Uma linha por load, com o nível de risco (0 = sem alerta ... 3 = vermelho) e os motivos.
    `prazos` (opcional) = saída de recebimento.avaliar_todas(): acrescenta a regra do horário de recebimento."""
    p, stats, linhas = paradas(notas), estatisticas_clusters(notas), []
    atencao, agenda_normal = set(stats.index[stats["atencao"]]), set(stats.index[stats["agenda_normal"]])
    vol_load = p.groupby("Load")["volume"].sum()
    corte = max(float(np.percentile(vol_load, config.VOLUME_ALTO_PERCENTIL)) if len(vol_load) else 0.0, config.VOLUME_ALTO_MIN_UN)
    for load, g in p.groupby("Load", sort=True):
        n, cidades = len(g), sorted(set(g["cidade"]))
        por_rede = {r: int((g["rede"] == r).sum()) for r in config.REDES}
        n_rede, presentes = sum(por_rede.values()), [r for r, q in por_rede.items() if q]
        nome_redes, al = " e ".join(presentes), []
        if n_rede:
            if all(por_rede.get(r, 0) > 0 for r in config.PAR_CRITICO):
                al.append((3, "ATAC_CARR", f"{' e '.join(config.PAR_CRITICO)} na mesma carga" + (f" · {n} entregas" if n >= 3 else "")))
            elif n >= 3:
                al.append((3, "ATAC_CARR", f"{n} entregas e uma é {nome_redes}: risco de não entregar tudo"))
            elif n == 2 and n_rede == 2:
                al.append((1, "ATAC_CARR", f"2 entregas em {nome_redes}, " + ("em cidades diferentes" if len(cidades) > 1 else "na mesma cidade")))
            elif n == 2:
                al.append((2, "ATAC_CARR", f"{nome_redes} + outro cliente (2 entregas)"))
        bbs = sorted({c for c in g["cluster"] if e_bb(c)})
        if len(bbs) >= 3:
            al.append((3, "BB", f"{len(bbs)} redes BB na mesma carga: {', '.join(bbs)}"))
        elif len(bbs) == 2:
            al.append((2, "BB", f"2 redes BB na mesma carga: {' e '.join(bbs)}"))
        aten = sorted(set(g["cluster"]) & atencao)
        if aten and n >= 3:
            al.append((1, "ATENCAO", f"Cluster com histórico de ocorrência: {', '.join(aten)}"))
        sem = sorted({c for c, a in zip(g["cluster"], g["agend"]) if c in agenda_normal and a == "Sem agendamento"})
        if sem:
            al.append((1, "AGENDA", f"Sem agendamento em cluster que costuma agendar: {', '.join(sem)}"))
        if n >= 5:
            al.append((1, "FRAC", f"Carga muito fracionada: {n} entregas"))
        if len(cidades) >= 3:
            al.append((1, "FRAC", f"{len(cidades)} cidades diferentes na mesma carga"))
        volume, pallets = float(g["volume"].sum()), float(g["pallets"].sum())
        alto = volume >= corte and n >= 2
        if alto:
            al.append((2 if n_rede else 1, "VOLUME", f"Quantidade alta: {_un(volume)} ({pallets:.1f} pallets) em {n} entregas"))
        pref_rede, pref_txt = preferencia(g)
        prazo_txt = ""
        if prazos is not None and len(prazos):
            pz = prazos[prazos["Load"].astype(str) == str(load)]
            ruim = pz[pz["situacao"] == "nao_cabe"]
            aperta = pz[pz["situacao"] == "apertado"]
            if len(ruim):
                w = ruim.sort_values("atraso_min", ascending=False).iloc[0]
                nv = 3 if w["atraso_min"] >= config.PRAZO_VERMELHO_MIN else 2
                prazo_txt = (f"Não dá tempo em {w['cliente']}: chegada prevista {tempo.hhmm(w['eta'])}, "
                             f"limite {tempo.hhmm(w['limite'])} ({w['atraso_min']:.0f} min de atraso)")
                al.append((nv, "PRAZO", prazo_txt))
            elif len(aperta):
                w = aperta.sort_values("folga").iloc[0]
                prazo_txt = f"Apertado em {w['cliente']}: chega {tempo.hhmm(w['eta'])}, limite {tempo.hhmm(w['limite'])} (folga de {w['folga']:.0f} min)"
                al.append((1, "PRAZO", prazo_txt))
        nivel = max([a[0] for a in al], default=0)
        al.sort(key=lambda a: -a[0])
        nome, icone = NIVEIS[nivel]
        motivo = "; ".join(a[2] for a in al[:3]) or (f"1 entrega em {nome_redes}" if n_rede and n == 1 else "Sem alerta")
        linhas.append(dict(
            Load=load, entregas=n, cidades=", ".join(cidades), clusters=", ".join(sorted(set(g["cluster"]))),
            redes=", ".join(presentes), nivel=nivel, nivel_nome=nome, icone=icone, motivo=motivo,
            codigos=sorted({a[1] for a in al}), destinos="; ".join(f"{r.cliente} ({r.cidade})" for r in g.itertuples()),
            notas=int(g["notas"].sum()), valor=float(g["valor"].sum()) if "valor" in g else 0.0,
            peso=float(g["peso"].sum()) if "peso" in g else 0.0, ocorrencias=int(g["ocorr"].sum()),
            atrasos=int(g["atraso"].sum()), volume=volume, pallets=pallets, volume_alto=bool(volume >= corte),
            pref_rede=pref_rede, preferencia=pref_txt, prazo=prazo_txt, **prioridade_quantidade(g)))
    return pd.DataFrame(linhas)


def enriquecer(notas: pd.DataFrame, prazos: pd.DataFrame | None = None) -> pd.DataFrame:
    """Acrescenta às notas o que vem da carga: nível de risco, quantidade de entregas e volume da carga."""
    av = avaliar_cargas(notas, prazos).set_index("Load")
    k = notas["Load"]
    faixa = av["entregas"].map(lambda e: str(e) if e < 4 else "4 ou mais")
    return notas.assign(NivelCarga=k.map(av["icone"] + " " + av["nivel_nome"]), EntregasCarga=k.map(av["entregas"]),
                        FaixaEntregas=k.map(faixa),
                        VolumeCarga=k.map(av["volume_alto"].map({True: "Alto", False: "Normal"})),
                        RedePreferencial=k.map(av["pref_rede"].replace("", np.nan)).fillna("-"))


def resumo_da_load(av: pd.DataFrame, load) -> dict | None:
    if av is None or av.empty:
        return None
    r = av[av["Load"].astype(str) == str(load)]
    return r.iloc[0].to_dict() if len(r) else None


def evidencias(av: pd.DataFrame) -> pd.DataFrame:
    """Para cada regra: quantas cargas ela pega e quanto das notas dessas cargas teve ocorrência/atraso.
    Mostra se a regra realmente separa carga ruim de carga boa."""
    def linha(nome, d):
        n = int(d["notas"].sum())
        return dict(regra=nome, cargas=len(d), notas=n, pct_ocorr=round(100 * d["ocorrencias"].sum() / n) if n else 0,
                    pct_atraso=round(100 * d["atrasos"].sum() / n) if n else 0)
    sem = av[av["codigos"].map(len) == 0]
    return pd.DataFrame([linha("Todas as cargas", av)] + [linha(t, av[av["codigos"].map(lambda c, k=k: k in c)])
                                                          for k, t in CODIGOS.items()] + [linha("Cargas sem nenhum alerta", sem)])
