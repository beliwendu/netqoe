"""Gera figuras e números para o relatório escrito (Overleaf) a partir dos"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from netqoe import analytics, db
from netqoe.config import CLASSES

COR = {"Excelente": "#2e7d32", "Bom": "#66a832", "Regular": "#e0a100", "Ruim": "#e65100", "Indisponível": "#b71c1c"}


def tex(s):
    return str(s).replace("\\", "/").replace("&", "\\&").replace("%", "\\%").replace("_", "\\_").replace("#", "\\#")


def num(v, d=1):
    return "--" if v is None else f"{v:.{d}f}".replace(".", "{,}")


def letra(i):
    return "ABCDEFGH"[i]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="netqoe.db")
    p.add_argument("--saida", default="resultados")
    p.add_argument("--incluir-demo", action="store_true")
    a = p.parse_args()
    out = Path(a.saida); out.mkdir(parents=True, exist_ok=True)
    con = db.conectar(a.db)
    sites = [dict(s) for s in con.execute("SELECT * FROM sites ORDER BY criado_em")]
    if not a.incluir_demo:
        sites = [s for s in sites if not s["demo"]]
    sites = [s for s in sites if con.execute("SELECT COUNT(*) FROM amostras WHERE site_id=?", (s["id"],)).fetchone()[0]]
    if not sites:
        sys.exit("Nenhum local real no banco. Rode o agente primeiro.")

    linhas_tab, linhas_ev, macros = [], [], []
    fig_c, ax_c = plt.subplots(figsize=(7, 0.8 + 0.6 * len(sites)))
    fig_h, ax_h = plt.subplots(figsize=(7, 3))
    for i, s in enumerate(sites):
        am, vel = analytics.carregar(con, s["id"])
        r = analytics.resumo(am, vel, s)
        if not r["n"]:
            continue
        L = letra(i)
        v = r.get("velocidade", {})
        for nome, val in [("nome", tex(s["nome"])), ("tipo", tex(s["tipo"] or "--")),
                          ("n", r["n"]), ("horas", num(r["n"] * r["intervalo_s"] / 3600)),
                          ("inicio", r["inicio_local"][:16].replace("T", " ")),
                          ("fim", r["fim_local"][:16].replace("T", " ")),
                          ("disp", num(r["disponibilidade"], 2)), ("nota", num(r["nota"])),
                          ("rtt", num(r["rtt_medio"])), ("rttpn", num(r["rtt_p95"])),
                          ("jit", num(r["jitter_medio"])), ("jitpn", num(r["jitter_p95"])),
                          ("perda", num(r["perda_media"], 2)), ("gw", num(r["gw_rtt_medio"])),
                          ("dns", num(r["dns_medio"])),
                          ("eventos", r["n_eventos"]), ("mindeg", num(r["min_degradado"], 0)),
                          ("evlocal", r["eventos_rede_local"]), ("evext", r["eventos_externos"]),
                          ("bomexc", num(r["classes"]["Excelente"] + r["classes"]["Bom"])),
                          ("down", num(v.get("down_medio"))), ("up", num(v.get("up_medio"))),
                          ("nvel", v.get("n", 0)), ("pplano", num(v.get("perc_do_plano"), 0)),
                          ("plano", num(s["plano_down"], 0) if s["plano_down"] else "--")]:
            macros.append(f"\\newcommand{{\\NQ{L}{nome}}}{{{val}}}")
        linhas_tab.append(f"{tex(s['nome'])} & {r['n']} & {num(r['n'] * r['intervalo_s'] / 3600)} & {num(r['disponibilidade'], 2)} & "
                          f"{num(r['rtt_medio'])} ({num(r['rtt_p95'])}) & {num(r['jitter_medio'])} & "
                          f"{num(r['perda_media'], 2)} & {r['n_eventos']} & {num(v.get('down_medio'))} \\\\")
        for e in r["eventos"]:
            linhas_ev.append(f"{tex(s['nome'])} & {e['inicio_local'][:16].replace('T', ' ')} & {num(e['duracao_min'], 0)} & "
                             f"{e['pior_classe']} & {e['causa']} & {num(e['rtt_medio'])} & {num(e['perda_media'])} \\\\")

        ts = [datetime.fromisoformat(x["ts_local"]) for x in am]
        f, (g1, g2) = plt.subplots(2, 1, figsize=(7.5, 4), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
        g1.plot(ts, [x["rtt_avg"] for x in am], lw=.7, color="#1f4fd1", label="Latência (ms)")
        g1.plot(ts, [x["jitter"] for x in am], lw=.6, color="#e0a100", label="Jitter (ms)")
        g1.plot(ts, [x["gw_rtt"] for x in am], lw=.5, color="#8a93a6", ls="--", label="Roteador (ms)")
        for e in r["eventos"]:
            g1.axvspan(datetime.fromtimestamp(e["inicio"]).astimezone(ts[0].tzinfo),
                       datetime.fromtimestamp(e["fim"]).astimezone(ts[0].tzinfo), color="#b71c1c", alpha=.15)
        g1.set_ylabel("ms"); g1.legend(fontsize=7, loc="upper left"); g1.grid(alpha=.3)
        g1.set_title(s["nome"], fontsize=10)
        g2.bar(ts, [x["loss"] or 0 for x in am], width=1 / 1440, color=[COR[x["classe"]] for x in am])
        g2.set_ylabel("perda %"); g2.set_ylim(0, 100); g2.grid(alpha=.3)
        g2.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m %Hh"))
        f.autofmt_xdate(); f.tight_layout()
        f.savefig(out / f"fig_latencia_{L}.png", dpi=180); plt.close(f)

        esq = 0
        for c in CLASSES:
            w = r["classes"][c]
            ax_c.barh(s["nome"], w, left=esq, color=COR[c], label=c if i == 0 else None)
            esq += w
        ax_h.plot([h["hora"] for h in r["por_hora"]], [h["rtt_medio"] for h in r["por_hora"]], marker="o", ms=3, label=s["nome"])

    ax_c.set_xlim(0, 100); ax_c.set_xlabel("% do tempo"); ax_c.legend(ncol=5, fontsize=7, loc="lower center", bbox_to_anchor=(.5, 1))
    fig_c.tight_layout(); fig_c.savefig(out / "fig_classes.png", dpi=180)
    ax_h.set_xlabel("hora do dia"); ax_h.set_ylabel("latência média (ms)"); ax_h.set_xticks(range(0, 24, 2)); ax_h.grid(alpha=.3); ax_h.legend(fontsize=7)
    fig_h.tight_layout(); fig_h.savefig(out / "fig_hora.png", dpi=180)

    with open(out / "resultados.tex", "w", encoding="utf-8") as f:
        f.write("% Gerado automaticamente por tools/analise.py -- não editar à mão\n")
        f.write("\\newcommand{\\NQdadosreais}{1}\n")
        f.write("\n".join(macros) + "\n\n")
        f.write("\\newcommand{\\NQtabelaresumo}{%\n" + "\n".join(linhas_tab) + "}\n\n")
        f.write("\\newcommand{\\NQtabelaeventos}{%\n" + ("\n".join(linhas_ev) or "\\multicolumn{7}{c}{Nenhum evento registrado} \\\\") + "}\n")
    print(f"OK: {len(sites)} local(is). Arquivos em {out.resolve()}")


if __name__ == "__main__":
    main()
