"""Armazenamento em SQLite (um arquivo, sem servidor de banco)."""
import os
import sqlite3
import time
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS sites (
    id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    tipo TEXT,
    plano_down REAL,
    plano_up REAL,
    demo INTEGER DEFAULT 0,
    criado_em REAL
);
CREATE TABLE IF NOT EXISTS amostras (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id TEXT NOT NULL,
    ts REAL NOT NULL,            -- epoch (s)
    ts_local TEXT NOT NULL,      -- ISO com fuso do agente
    alvo TEXT,
    metodo TEXT,
    rtt_avg REAL, rtt_min REAL, rtt_max REAL,
    jitter REAL, loss REAL,
    gw_rtt REAL, gw_loss REAL,
    dns_ms REAL,
    classe TEXT NOT NULL,
    UNIQUE(site_id, ts)
);
CREATE INDEX IF NOT EXISTS ix_amostras_site_ts ON amostras(site_id, ts);
CREATE TABLE IF NOT EXISTS velocidades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id TEXT NOT NULL,
    ts REAL NOT NULL,
    ts_local TEXT NOT NULL,
    down_mbps REAL, up_mbps REAL, ping_ms REAL, servidor TEXT,
    UNIQUE(site_id, ts)
);
CREATE TABLE IF NOT EXISTS alertas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id TEXT NOT NULL,
    ts REAL NOT NULL,
    ts_local TEXT NOT NULL,
    severidade TEXT,
    mensagem TEXT,
    UNIQUE(site_id, ts, mensagem)
);
"""

DB_PADRAO = os.environ.get("NETQOE_DB", "netqoe.db")


def conectar(caminho=None):
    con = sqlite3.connect(caminho or DB_PADRAO, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def agora():
    t = time.time()
    return t, datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")


def upsert_site(con, site_id, nome, tipo=None, plano_down=None, plano_up=None, demo=0):
    con.execute(
        """INSERT INTO sites(id, nome, tipo, plano_down, plano_up, demo, criado_em)
           VALUES(?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET nome=excluded.nome,
             tipo=COALESCE(excluded.tipo, sites.tipo),
             plano_down=COALESCE(excluded.plano_down, sites.plano_down),
             plano_up=COALESCE(excluded.plano_up, sites.plano_up)""",
        (site_id, nome, tipo, plano_down, plano_up, demo, time.time()),
    )
    con.commit()


def inserir_amostra(con, a):
    con.execute(
        """INSERT OR IGNORE INTO amostras(site_id, ts, ts_local, alvo, metodo, rtt_avg, rtt_min,
             rtt_max, jitter, loss, gw_rtt, gw_loss, dns_ms, classe)
           VALUES(:site_id,:ts,:ts_local,:alvo,:metodo,:rtt_avg,:rtt_min,:rtt_max,:jitter,:loss,
             :gw_rtt,:gw_loss,:dns_ms,:classe)""",
        a,
    )
    con.commit()


def inserir_velocidade(con, v):
    con.execute(
        """INSERT OR IGNORE INTO velocidades(site_id, ts, ts_local, down_mbps, up_mbps, ping_ms, servidor)
           VALUES(:site_id,:ts,:ts_local,:down_mbps,:up_mbps,:ping_ms,:servidor)""",
        v,
    )
    con.commit()


def inserir_alerta(con, site_id, ts, ts_local, severidade, mensagem):
    con.execute(
        "INSERT OR IGNORE INTO alertas(site_id, ts, ts_local, severidade, mensagem) VALUES(?,?,?,?,?)",
        (site_id, ts, ts_local, severidade, mensagem),
    )
    con.commit()


def mesclar(destino, origem):
    con = conectar(destino)
    con.execute("ATTACH DATABASE ? AS o", (origem,))
    con.execute("INSERT OR IGNORE INTO sites SELECT * FROM o.sites")
    for tab, cols in [
        ("amostras", "site_id, ts, ts_local, alvo, metodo, rtt_avg, rtt_min, rtt_max, jitter, loss, gw_rtt, gw_loss, dns_ms, classe"),
        ("velocidades", "site_id, ts, ts_local, down_mbps, up_mbps, ping_ms, servidor"),
        ("alertas", "site_id, ts, ts_local, severidade, mensagem"),
    ]:
        con.execute(f"INSERT OR IGNORE INTO {tab}({cols}) SELECT {cols} FROM o.{tab}")
    con.commit()
    con.execute("DETACH DATABASE o")
    con.close()
