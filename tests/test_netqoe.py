import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from netqoe import analytics, db
from netqoe.classify import classificar, apps_afetadas, causa_provavel
from netqoe.probes import parse_ping, jitter_ms, resumo_rtts

WIN_PT = """Disparando 8.8.8.8 com 32 bytes de dados:
Resposta de 8.8.8.8: bytes=32 tempo=15ms TTL=117
Resposta de 8.8.8.8: bytes=32 tempo=19ms TTL=117
Esgotado o tempo limite do pedido.
Resposta de 8.8.8.8: bytes=32 tempo<1ms TTL=117
"""
LINUX = """64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=12.3 ms
64 bytes from 1.1.1.1: icmp_seq=2 ttl=57 time=14.1 ms
"""


def test_parse_windows_pt():
    assert parse_ping(WIN_PT) == [15, 19, 0.5]


def test_parse_linux():
    assert parse_ping(LINUX) == [12.3, 14.1]


def test_resumo_perda():
    r = resumo_rtts(parse_ping(WIN_PT), 4)
    assert r["loss"] == 25.0 and r["rtt_min"] == 0.5


def test_jitter():
    assert jitter_ms([10, 20, 10]) == 10
    assert jitter_ms([]) is None


def test_classes():
    assert classificar(20, 2, 0) == "Excelente"
    assert classificar(80, 2, 0) == "Bom"
    assert classificar(20, 25, 0) == "Regular"
    assert classificar(20, 2, 5) == "Ruim"
    assert classificar(None, None, 100) == "Indisponível"


def test_apps_e_causa():
    assert "Jogos online / acesso remoto" in apps_afetadas(80, 5, 0)
    assert apps_afetadas(20, 2, 0) == []
    assert causa_provavel(gw_loss=60, net_loss=60) == "rede local"
    assert causa_provavel(gw_loss=0, net_loss=100, gw_rtt=2) == "conexão externa"


def test_eventos_e_resumo():
    with tempfile.TemporaryDirectory() as d:
        con = db.conectar(os.path.join(d, "t.db"))
        db.upsert_site(con, "x", "X", plano_down=100)
        seq = ["Excelente"] * 5 + ["Indisponível"] * 4 + ["Bom"] * 3 + ["Ruim"] + ["Bom"]
        for i, c in enumerate(seq):
            loss = 100.0 if c == "Indisponível" else (5.0 if c == "Ruim" else 0.0)
            rtt = None if loss == 100 else 20.0
            db.inserir_amostra(con, {"site_id": "x", "ts": 1_700_000_000 + 60 * i,
                                     "ts_local": f"2026-12-06T10:{i:02d}:00-03:00", "alvo": "a", "metodo": "t",
                                     "rtt_avg": rtt, "rtt_min": rtt, "rtt_max": rtt, "jitter": 1.0 if rtt else None,
                                     "loss": loss, "gw_rtt": 2.0, "gw_loss": 0.0, "dns_ms": 10, "classe": c})
        am, vel = analytics.carregar(con, "x")
        r = analytics.resumo(am, vel, {"plano_down": 100})
        assert r["n"] == len(seq)
        assert r["n_eventos"] == 1
        assert r["eventos"][0]["duracao_min"] == 4
        assert r["eventos"][0]["causa"] == "conexão externa"
        assert r["disponibilidade"] == round(100 * (len(seq) - 4) / len(seq), 2)
        con.close()


def test_mesclar():
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "a.db"), os.path.join(d, "b.db")
        cb = db.conectar(b)
        db.upsert_site(cb, "y", "Y")
        db.inserir_alerta(cb, "y", 1, "2026-01-01T00:00:00", "info", "oi")
        cb.close()
        db.mesclar(a, b); db.mesclar(a, b)
        ca = db.conectar(a)
        assert ca.execute("SELECT COUNT(*) FROM alertas").fetchone()[0] == 1
        ca.close()
