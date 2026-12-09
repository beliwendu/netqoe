"""Gera uma rede SIMULADA de perfil 4G (marcada como simulada: demo=1 e"""
import argparse
import math
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from netqoe import db
from netqoe.classify import classificar

TZ = timezone(timedelta(hours=-3))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="netqoe_final.db")
    p.add_argument("--inicio", default="2026-12-07T08:00")
    p.add_argument("--horas", type=float, default=24)
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()
    rnd = random.Random(a.seed)
    con = db.conectar(a.db)
    sid = "notebook-4g-simulado"
    db.upsert_site(con, sid, "Notebook 4G (simulado)", "4G roteado (simulado)", None, None, demo=1)
    t0 = datetime.fromisoformat(a.inicio).replace(tzinfo=TZ)
    n = int(a.horas * 60)
    def em(h, m):
        alvo = t0.replace(hour=h, minute=m)
        if alvo < t0:
            alvo += timedelta(days=1)
        return int((alvo - t0).total_seconds() // 60)
    episodios = [(em(13, 5), 5, "local"), (em(19, 41), 12, "congest"), (em(2, 10), 7, "queda")]
    for i in range(n):
        t = t0 + timedelta(minutes=i, seconds=rnd.uniform(-1, 1))
        h = t.hour + t.minute / 60
        pico = 1 + 0.55 * math.exp(-((h - 20.5) ** 2) / 3) + 0.2 * math.exp(-((h - 12.5) ** 2) / 2)
        rtt = max(28, rnd.gauss(47, 7) * pico + (rnd.random() < 0.02) * rnd.uniform(40, 120))
        jit = max(1.5, rnd.lognormvariate(math.log(8), 0.45) * pico)
        perdidos = sum(rnd.random() < 0.0012 * pico ** 2 for _ in range(20))
        loss = 5.0 * perdidos
        gw_rtt, gw_loss = max(2, rnd.gauss(7, 3)), 0.0
        for ini, dur, tipo in episodios:
            if ini <= i < ini + dur:
                if tipo == "congest":
                    rtt, jit, loss = rnd.uniform(160, 240), rnd.uniform(35, 65), rnd.choice([10, 15, 20, 25])
                elif tipo == "queda":
                    rtt, jit, loss = None, None, 100.0
                elif tipo == "local":
                    gw_rtt, gw_loss = rnd.uniform(70, 140), rnd.choice([30, 40, 60])
                    rtt, jit, loss = rnd.uniform(150, 260), rnd.uniform(40, 80), rnd.choice([30, 40, 60])
        db.inserir_amostra(con, {
            "site_id": sid, "ts": t.timestamp(), "ts_local": t.isoformat(timespec="seconds"),
            "alvo": "1.1.1.1", "metodo": "simulado",
            "rtt_avg": None if rtt is None else round(rtt, 2), "rtt_min": None, "rtt_max": None,
            "jitter": None if jit is None else round(jit, 2), "loss": loss,
            "gw_rtt": round(gw_rtt, 2), "gw_loss": gw_loss,
            "dns_ms": round(max(8, rnd.gauss(38, 14)), 2),
            "classe": classificar(rtt, jit, loss)})
    print(f"{n} medições simuladas gravadas em {a.db} (site {sid})")


if __name__ == "__main__":
    main()
