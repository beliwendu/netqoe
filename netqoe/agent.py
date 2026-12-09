"""Agente de coleta do NetQoE."""
import json
import os
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import db, probes
from .classify import classificar, causa_provavel, apps_afetadas
from .config import (PADRAO_ALVOS, PADRAO_INTERVALO, PADRAO_PINGS,
                     PADRAO_SPEEDTEST_MIN, PADRAO_DNS_NOME, EVENTO_MIN_AMOSTRAS,
                     VEL_META_INSTANTANEA)

RUINS = ("Ruim", "Indisponível")


def slug(nome):
    s = re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-")
    return s or "site"


def melhor_alvo(resultados):
    def chave(item):
        _, r = item
        return (r["loss"] if r["loss"] is not None else 100,
                r["rtt_avg"] if r["rtt_avg"] is not None else 1e9)
    return min(resultados.items(), key=chave)


def medir_ciclo(site_id, alvos, n_pings, gateway, dns_nome):
    ts, ts_local = db.agora()
    with ThreadPoolExecutor(max_workers=len(alvos) + 1) as ex:
        f_gw = ex.submit(probes.ping, gateway, n_pings) if gateway else None
        futuros = {alvo: ex.submit(probes.ping, alvo, n_pings) for alvo in alvos}
        gw = f_gw.result() if f_gw else None
        resultados = {alvo: f.result() for alvo, f in futuros.items()}
    alvo, r = melhor_alvo(resultados)
    amostra = {
        "site_id": site_id, "ts": ts, "ts_local": ts_local,
        "alvo": alvo, "metodo": r.get("metodo", "icmp"),
        "rtt_avg": r["rtt_avg"], "rtt_min": r["rtt_min"], "rtt_max": r["rtt_max"],
        "jitter": r["jitter"], "loss": r["loss"],
        "gw_rtt": gw["rtt_avg"] if gw else None,
        "gw_loss": gw["loss"] if gw else None,
        "dns_ms": probes.dns_ms(dns_nome),
    }
    amostra["classe"] = classificar(amostra["rtt_avg"], amostra["jitter"], amostra["loss"])
    return amostra


class Alertador:

    def __init__(self, con, site_id, telegram=None):
        self.con, self.site_id, self.telegram = con, site_id, telegram
        self.ruins_seguidas = 0
        self.inicio = None
        self.em_evento = False

    def processar(self, a):
        msgs = []
        if a["classe"] in RUINS:
            self.ruins_seguidas += 1
            if self.ruins_seguidas == 1:
                self.inicio = a
            if self.ruins_seguidas == EVENTO_MIN_AMOSTRAS and not self.em_evento:
                self.em_evento = True
                causa = causa_provavel(a["gw_loss"], a["loss"], a["gw_rtt"])
                apps = ", ".join(apps_afetadas(a["rtt_avg"], a["jitter"], a["loss"])) or "-"
                sev = "crítico" if a["classe"] == "Indisponível" else "alto"
                msgs.append((sev, f"Conexão {a['classe'].upper()} desde {self.inicio['ts_local'][11:16]}. "
                                  f"Causa provável: {causa}. Aplicações afetadas: {apps}."))
        else:
            if self.em_evento:
                dur = (a["ts"] - self.inicio["ts"]) / 60
                msgs.append(("info", f"Conexão normalizada após {dur:.0f} min de degradação."))
            self.ruins_seguidas, self.em_evento, self.inicio = 0, False, None
        for sev, msg in msgs:
            db.inserir_alerta(self.con, self.site_id, a["ts"], a["ts_local"], sev, msg)
            print(f"[ALERTA/{sev}] {msg}")
            self._telegram(msg)

    def _telegram(self, msg):
        if not self.telegram:
            return
        token, chat = self.telegram
        try:
            dados = urllib.parse.urlencode({"chat_id": chat, "text": f"NetQoE: {msg}"}).encode()
            urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", dados, timeout=10)
        except OSError as e:
            print(f"[telegram] falhou: {e}")


def enviar_servidor(url, token, tipo, payload):
    try:
        req = urllib.request.Request(
            url.rstrip("/") + "/api/ingest",
            data=json.dumps({"tipo": tipo, "dados": payload}).encode(),
            headers={"Content-Type": "application/json", "X-Token": token or ""},
        )
        urllib.request.urlopen(req, timeout=10)
    except OSError as e:
        print(f"[servidor] envio falhou (dado mantido localmente): {e}")


def rodar(args):
    con = db.conectar(args.db)
    site_id = args.id or slug(args.site)
    db.upsert_site(con, site_id, args.site, args.tipo, args.plano_down, args.plano_up)
    gateway = args.gateway or probes.gateway_padrao()
    telegram = None
    if os.environ.get("NETQOE_TELEGRAM_TOKEN") and os.environ.get("NETQOE_TELEGRAM_CHAT"):
        telegram = (os.environ["NETQOE_TELEGRAM_TOKEN"], os.environ["NETQOE_TELEGRAM_CHAT"])
    alertador = Alertador(con, site_id, telegram)
    print(f"NetQoE agente | site={args.site} ({site_id}) | gateway={gateway or 'não detectado'} "
          f"| alvos={args.alvos} | intervalo={args.intervalo}s | banco={args.db}")
    if args.servidor:
        enviar_servidor(args.servidor, args.token, "site",
                        {"id": site_id, "nome": args.site, "tipo": args.tipo,
                         "plano_down": args.plano_down, "plano_up": args.plano_up})
    ultimo_speed = 0.0
    while True:
        inicio = time.time()
        a = medir_ciclo(site_id, args.alvos, args.pings, gateway, PADRAO_DNS_NOME)
        db.inserir_amostra(con, a)
        alertador.processar(a)
        print(f"{a['ts_local']}  {a['classe']:<12} rtt={a['rtt_avg']} ms  jitter={a['jitter']} ms  "
              f"perda={a['loss']}%  gw={a['gw_rtt']} ms/{a['gw_loss']}%  dns={a['dns_ms']} ms")
        if args.servidor:
            enviar_servidor(args.servidor, args.token, "amostra", a)

        if args.speedtest_min > 0 and time.time() - ultimo_speed >= args.speedtest_min * 60 \
                and a["classe"] != "Indisponível":
            ultimo_speed = time.time()
            v = probes.speedtest()
            if v:
                ts, ts_local = db.agora()
                v.update({"site_id": site_id, "ts": ts, "ts_local": ts_local})
                db.inserir_velocidade(con, v)
                print(f"   velocidade: {v['down_mbps']} / {v['up_mbps']} Mbps ({v['servidor']})")
                if args.plano_down and v["down_mbps"] < VEL_META_INSTANTANEA * args.plano_down:
                    msg = (f"Download de {v['down_mbps']:.1f} Mbps, abaixo de 40% do contratado "
                           f"({args.plano_down:.0f} Mbps).")
                    db.inserir_alerta(con, site_id, ts, ts_local, "alto", msg)
                    alertador._telegram(msg)
                if args.servidor:
                    enviar_servidor(args.servidor, args.token, "velocidade", v)
        if args.uma_vez:
            break
        time.sleep(max(1, args.intervalo - (time.time() - inicio)))


def adicionar_argumentos(p):
    p.add_argument("--site", required=True, help='Nome do local, ex.: "Casa Gabs" ou "Clínica X"')
    p.add_argument("--id", help="Identificador curto (padrão: gerado do nome)")
    p.add_argument("--tipo", default=None, help="residência, clínica, escola, escritório...")
    p.add_argument("--plano-down", type=float, default=None, help="Download contratado (Mbps)")
    p.add_argument("--plano-up", type=float, default=None, help="Upload contratado (Mbps)")
    p.add_argument("--alvos", nargs="+", default=PADRAO_ALVOS)
    p.add_argument("--gateway", default=None, help="IP do roteador (padrão: detecta sozinho)")
    p.add_argument("--intervalo", type=int, default=PADRAO_INTERVALO, help="segundos entre ciclos")
    p.add_argument("--pings", type=int, default=PADRAO_PINGS, help="pacotes por alvo por ciclo")
    p.add_argument("--speedtest-min", type=int, default=PADRAO_SPEEDTEST_MIN,
                   help="minutos entre testes de velocidade (0 desliga)")
    p.add_argument("--servidor", default=None, help="URL do servidor central (opcional)")
    p.add_argument("--token", default=os.environ.get("NETQOE_TOKEN"), help="token do servidor")
    p.add_argument("--db", default=db.DB_PADRAO)
    p.add_argument("--uma-vez", action="store_true", help="faz um ciclo só (teste)")
