"""Gera um local de DEMONSTRAÇÃO com dados SINTÉTICOS (marcado demo=1)."""
import argparse
import math
import random
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from netqoe import db
from netqoe.classify import classificar


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="netqoe.db")
    p.add_argument("--horas", type=float, default=48)
    p.add_argument("--seed", type=int, default=7)
    a = p.parse_args()
    random.seed(a.seed)
    con = db.conectar(a.db)
    sid = "demo"
    db.upsert_site(con, sid, "DEMO - dados sintéticos", "demonstração", 200, 100, demo=1)
    fim = time.time()
    t = fim - a.horas * 3600
    while t < fim:
        hora = datetime.fromtimestamp(t).hour + datetime.fromtimestamp(t).minute / 60
        pico = 1 + 0.8 * math.exp(-((hora - 20.5) ** 2) / 4)
        rtt = random.gauss(22, 3) * pico
        jit = abs(random.gauss(2.5, 1.2)) * pico
        loss = 0.0 if random.random() > 0.03 * pico else random.choice([10, 10, 20, 30])
        gw_rtt, gw_loss = abs(random.gauss(2, 0.6)), 0.0
        if fim - 30 * 3600 < t < fim - 30 * 3600 + 900:
            rtt, jit, loss = None, None, 100.0
        if fim - 8 * 3600 < t < fim - 8 * 3600 + 600:
            gw_rtt, gw_loss, rtt, jit, loss = 85, 30, 180, 45, 20
        ts_local = datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")
        db.inserir_amostra(con, {
            "site_id": sid, "ts": t, "ts_local": ts_local, "alvo": "1.1.1.1", "metodo": "sintetico",
            "rtt_avg": None if rtt is None else round(rtt, 1), "rtt_min": None, "rtt_max": None,
            "jitter": None if jit is None else round(jit, 1), "loss": loss,
            "gw_rtt": round(gw_rtt, 1), "gw_loss": gw_loss, "dns_ms": round(abs(random.gauss(25, 8)), 1),
            "classe": classificar(rtt, jit, loss)})
        if int(t) % 3600 < 60:
            db.inserir_velocidade(con, {"site_id": sid, "ts": t, "ts_local": ts_local,
                                        "down_mbps": round(random.gauss(185, 15) / pico, 1),
                                        "up_mbps": round(random.gauss(95, 6), 1), "ping_ms": None,
                                        "servidor": "sintético"})
        t += 60
    print(f"Site 'demo' (sintético) gerado em {a.db}")


if __name__ == "__main__":
    main()
