"""Servidor web do NetQoE: dashboard, API JSON, relatório e recepção de dados."""
import csv
import io
import os

from flask import Flask, Response, abort, jsonify, render_template, request

from . import analytics, db
from .classify import classificar

TOKEN = os.environ.get("NETQOE_TOKEN")


def criar_app(caminho_db=None):
    app = Flask(__name__)
    caminho = caminho_db or db.DB_PADRAO

    def con():
        return db.conectar(caminho)

    def site_ou_404(c, site_id):
        s = c.execute("SELECT * FROM sites WHERE id=?", (site_id,)).fetchone()
        if not s:
            abort(404, "site não encontrado")
        return dict(s)

    def horas_param():
        h = request.args.get("horas", "24")
        return None if h in ("tudo", "0", "") else float(h)

    @app.get("/")
    def dashboard():
        return render_template("dashboard.html")

    @app.get("/api/sites")
    def sites():
        c = con()
        rows = c.execute("""SELECT s.*, (SELECT COUNT(*) FROM amostras a WHERE a.site_id=s.id) AS n,
                                   (SELECT MAX(ts) FROM amostras a WHERE a.site_id=s.id) AS ultima
                            FROM sites s ORDER BY s.nome""").fetchall()
        return jsonify([dict(r) for r in rows])

    @app.get("/api/resumo/<site_id>")
    def resumo(site_id):
        c = con()
        s = site_ou_404(c, site_id)
        amostras, vel = analytics.carregar(c, site_id, horas=horas_param())
        r = analytics.resumo(amostras, vel, s)
        r["site"] = s
        return jsonify(r)

    @app.get("/api/serie/<site_id>")
    def serie(site_id):
        c = con()
        site_ou_404(c, site_id)
        amostras, vel = analytics.carregar(c, site_id, horas=horas_param())
        return jsonify({
            "amostras": [{k: a[k] for k in ("ts", "ts_local", "rtt_avg", "jitter", "loss", "gw_rtt", "dns_ms", "classe")}
                         for a in amostras],
            "velocidades": vel,
        })

    @app.get("/api/alertas/<site_id>")
    def alertas(site_id):
        c = con()
        rows = c.execute("SELECT * FROM alertas WHERE site_id=? ORDER BY ts DESC LIMIT 50", (site_id,)).fetchall()
        return jsonify([dict(r) for r in rows])

    @app.get("/relatorio/<site_id>")
    def relatorio(site_id):
        c = con()
        s = site_ou_404(c, site_id)
        h = horas_param()
        amostras, vel = analytics.carregar(c, site_id, horas=h)
        r = analytics.resumo(amostras, vel, s)
        alertas = [dict(x) for x in c.execute(
            "SELECT * FROM alertas WHERE site_id=? ORDER BY ts DESC LIMIT 30", (site_id,))]
        return render_template("relatorio.html", s=s, r=r, horas=h, alertas=alertas)

    @app.get("/export/<site_id>.csv")
    def exportar(site_id):
        c = con()
        site_ou_404(c, site_id)
        amostras, _ = analytics.carregar(c, site_id, horas=horas_param())
        buf = io.StringIO()
        if amostras:
            w = csv.DictWriter(buf, fieldnames=list(amostras[0].keys()))
            w.writeheader(); w.writerows(amostras)
        return Response(buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=netqoe_{site_id}.csv"})

    @app.post("/api/ingest")
    def ingest():
        if TOKEN and request.headers.get("X-Token") != TOKEN:
            abort(401)
        corpo = request.get_json(force=True)
        tipo, d = corpo.get("tipo"), corpo.get("dados", {})
        c = con()
        if tipo == "site":
            db.upsert_site(c, d["id"], d["nome"], d.get("tipo"), d.get("plano_down"), d.get("plano_up"))
        elif tipo == "amostra":
            d["classe"] = classificar(d.get("rtt_avg"), d.get("jitter"), d.get("loss"))
            db.inserir_amostra(c, d)
        elif tipo == "velocidade":
            db.inserir_velocidade(c, d)
        else:
            abort(400)
        return jsonify({"ok": True})

    return app
