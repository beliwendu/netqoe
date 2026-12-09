"""Linha de comando do NetQoE."""
import argparse
import json

from . import agent, analytics, db


def main():
    p = argparse.ArgumentParser(prog="netqoe", description="NetQoE - monitoramento de qualidade da Internet")
    sub = p.add_subparsers(dest="cmd", required=True)

    agent.adicionar_argumentos(sub.add_parser("agente", help="roda o agente de coleta"))

    ps = sub.add_parser("servidor", help="abre o dashboard web")
    ps.add_argument("--porta", type=int, default=8000)
    ps.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 para acessar de outro aparelho")
    ps.add_argument("--db", default=db.DB_PADRAO)

    pm = sub.add_parser("mesclar", help="junta o banco de outro computador no banco principal")
    pm.add_argument("destino"); pm.add_argument("origem", nargs="+")

    pr = sub.add_parser("resumo", help="imprime os indicadores no terminal")
    pr.add_argument("--site", required=True, help="id do site")
    pr.add_argument("--horas", type=float, default=None)
    pr.add_argument("--db", default=db.DB_PADRAO)

    a = p.parse_args()
    if a.cmd == "agente":
        try:
            agent.rodar(a)
        except KeyboardInterrupt:
            print("\nAgente encerrado.")
    elif a.cmd == "servidor":
        from .server import criar_app
        print(f"Dashboard em http://{'localhost' if a.host == '127.0.0.1' else a.host}:{a.porta}")
        criar_app(a.db).run(host=a.host, port=a.porta)
    elif a.cmd == "mesclar":
        for o in a.origem:
            db.mesclar(a.destino, o)
            print(f"{o} -> {a.destino} ok")
    elif a.cmd == "resumo":
        con = db.conectar(a.db)
        site = con.execute("SELECT * FROM sites WHERE id=?", (a.site,)).fetchone()
        am, vel = analytics.carregar(con, a.site, horas=a.horas)
        r = analytics.resumo(am, vel, dict(site) if site else None)
        r.pop("ultima", None)
        print(json.dumps(r, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
