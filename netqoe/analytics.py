"""Indicadores, eventos de degradação e resumo (usado pelo dashboard,"""
import statistics
import time
from collections import Counter, defaultdict

from .classify import pontuacao, apps_afetadas, causa_provavel
from .config import (CLASSES, APLICACOES, EVENTO_MIN_AMOSTRAS, EVENTO_MAX_LACUNA,
                     VEL_META_MEDIA, VEL_META_INSTANTANEA)

RUINS = ("Ruim", "Indisponível")


def percentil(valores, p):
    vals = sorted(v for v in valores if v is not None)
    if not vals:
        return None
    k = (len(vals) - 1) * p / 100
    f, c = int(k), min(int(k) + 1, len(vals) - 1)
    return vals[f] + (vals[c] - vals[f]) * (k - f)


def media(valores):
    vals = [v for v in valores if v is not None]
    return statistics.fmean(vals) if vals else None


def carregar(con, site_id, horas=None, inicio=None, fim=None):
    if horas and not inicio:
        inicio = time.time() - horas * 3600
    q = "SELECT * FROM amostras WHERE site_id=?"
    p = [site_id]
    if inicio:
        q += " AND ts>=?"; p.append(inicio)
    if fim:
        q += " AND ts<=?"; p.append(fim)
    amostras = [dict(r) for r in con.execute(q + " ORDER BY ts", p)]
    qv = q.replace("amostras", "velocidades")
    vel = [dict(r) for r in con.execute(qv + " ORDER BY ts", p)]
    return amostras, vel


def intervalo_tipico(amostras):
    if len(amostras) < 2:
        return 60
    gaps = [b["ts"] - a["ts"] for a, b in zip(amostras, amostras[1:])]
    return statistics.median(gaps)


def eventos(amostras):
    passo = intervalo_tipico(amostras)
    evs, atual = [], []

    def fechar():
        if len(atual) >= EVENTO_MIN_AMOSTRAS:
            pior = max((a["classe"] for a in atual), key=CLASSES.index)
            causas = Counter(causa_provavel(a["gw_loss"], a["loss"], a["gw_rtt"]) for a in atual)
            apps = Counter(app for a in atual for app in apps_afetadas(a["rtt_avg"], a["jitter"], a["loss"]))
            evs.append({
                "inicio": atual[0]["ts"], "inicio_local": atual[0]["ts_local"],
                "fim": atual[-1]["ts"] + passo, "fim_local": atual[-1]["ts_local"],
                "duracao_min": round((atual[-1]["ts"] - atual[0]["ts"] + passo) / 60, 1),
                "amostras": len(atual),
                "pior_classe": pior,
                "causa": causas.most_common(1)[0][0],
                "apps": [a for a, _ in apps.most_common()],
                "rtt_medio": _r(media(a["rtt_avg"] for a in atual)),
                "perda_media": _r(media(a["loss"] for a in atual)),
            })

    for a in amostras:
        if a["classe"] in RUINS:
            if atual and a["ts"] - atual[-1]["ts"] > max(EVENTO_MAX_LACUNA, 3 * passo):
                fechar(); atual = []
            atual.append(a)
        else:
            fechar(); atual = []
    fechar()
    return evs


def _r(v, n=1):
    return None if v is None else round(v, n)


def resumo(amostras, velocidades, site=None):
    if not amostras:
        return {"n": 0}
    n = len(amostras)
    cont = Counter(a["classe"] for a in amostras)
    evs = eventos(amostras)
    passo = intervalo_tipico(amostras)
    duracao_h = (amostras[-1]["ts"] - amostras[0]["ts"] + passo) / 3600
    esperadas = duracao_h * 3600 / passo if passo else n

    apps = {app: round(100 * sum(1 for a in amostras
                                 if app in apps_afetadas(a["rtt_avg"], a["jitter"], a["loss"])) / n, 1)
            for app in APLICACOES}

    por_hora = defaultdict(list)
    for a in amostras:
        por_hora[int(a["ts_local"][11:13])].append(a)
    horas = [{
        "hora": h,
        "rtt_medio": _r(media(x["rtt_avg"] for x in por_hora[h])),
        "perc_ruim": round(100 * sum(1 for x in por_hora[h] if x["classe"] in RUINS) / len(por_hora[h]), 1),
        "n": len(por_hora[h]),
    } for h in sorted(por_hora)]

    res = {
        "n": n,
        "inicio_local": amostras[0]["ts_local"], "fim_local": amostras[-1]["ts_local"],
        "duracao_h": round(duracao_h, 1),
        "cobertura": round(min(100, 100 * n / esperadas), 1) if esperadas else None,
        "intervalo_s": round(passo),
        "disponibilidade": round(100 * (n - cont.get("Indisponível", 0)) / n, 2),
        "nota": round(statistics.fmean(pontuacao(a["classe"]) for a in amostras), 1),
        "classes": {c: round(100 * cont.get(c, 0) / n, 1) for c in CLASSES},
        "rtt_medio": _r(media(a["rtt_avg"] for a in amostras)),
        "rtt_p50": _r(percentil([a["rtt_avg"] for a in amostras], 50)),
        "rtt_p95": _r(percentil([a["rtt_avg"] for a in amostras], 95)),
        "jitter_medio": _r(media(a["jitter"] for a in amostras)),
        "jitter_p95": _r(percentil([a["jitter"] for a in amostras], 95)),
        "perda_media": _r(media(a["loss"] for a in amostras), 2),
        "perc_amostras_com_perda": round(100 * sum(1 for a in amostras if (a["loss"] or 0) > 0) / n, 1),
        "gw_rtt_medio": _r(media(a["gw_rtt"] for a in amostras)),
        "dns_medio": _r(media(a["dns_ms"] for a in amostras)),
        "eventos": evs,
        "n_eventos": len(evs),
        "min_degradado": round(sum(e["duracao_min"] for e in evs), 1),
        "eventos_rede_local": sum(1 for e in evs if e["causa"] == "rede local"),
        "eventos_externos": sum(1 for e in evs if e["causa"].startswith("conexão externa") or e["causa"].startswith("externa")),
        "apps": apps,
        "por_hora": horas,
        "classe_atual": amostras[-1]["classe"],
        "ultima": amostras[-1],
    }

    if velocidades:
        downs = [v["down_mbps"] for v in velocidades if v["down_mbps"] is not None]
        ups = [v["up_mbps"] for v in velocidades if v["up_mbps"] is not None]
        vel = {"n": len(velocidades), "down_medio": _r(media(downs)), "up_medio": _r(media(ups)),
               "down_min": _r(min(downs)) if downs else None, "down_max": _r(max(downs)) if downs else None}
        plano = (site or {}).get("plano_down")
        if plano and downs:
            vel["plano_down"] = plano
            vel["perc_do_plano"] = round(100 * statistics.fmean(downs) / plano, 1)
            vel["meta_media_ok"] = statistics.fmean(downs) >= VEL_META_MEDIA * plano
            vel["perc_testes_abaixo_40"] = round(100 * sum(1 for d in downs if d < VEL_META_INSTANTANEA * plano) / len(downs), 1)
        res["velocidade"] = vel
    return res
