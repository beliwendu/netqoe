"""Sondas de medição: ping (ICMP), gateway, DNS, TCP e teste de velocidade."""
import platform
import re
import socket
import statistics
import subprocess
import time

SISTEMA = platform.system().lower()

_RE_TEMPO = re.compile(r"(?:tempo|time|zeit|temps)\s*([=<])\s*([\d.,]+)\s*ms", re.IGNORECASE)


def parse_ping(saida):
    rtts = []
    for sinal, valor in _RE_TEMPO.findall(saida):
        v = float(valor.replace(",", "."))
        rtts.append(v / 2 if sinal == "<" else v)
    return rtts


def jitter_ms(rtts):
    if len(rtts) < 2:
        return 0.0 if rtts else None
    difs = [abs(b - a) for a, b in zip(rtts, rtts[1:])]
    return sum(difs) / len(difs)


def resumo_rtts(rtts, enviados):
    recebidos = len(rtts)
    loss = 100.0 * (enviados - recebidos) / enviados if enviados else None
    if not rtts:
        return {"rtt_avg": None, "rtt_min": None, "rtt_max": None,
                "jitter": None, "loss": loss, "enviados": enviados}
    return {
        "rtt_avg": round(statistics.fmean(rtts), 2),
        "rtt_min": round(min(rtts), 2),
        "rtt_max": round(max(rtts), 2),
        "jitter": round(jitter_ms(rtts), 2),
        "loss": round(loss, 2),
        "enviados": enviados,
    }


def ping(host, n=10, timeout_s=1.0):
    if SISTEMA == "windows":
        cmd = ["ping", "-n", str(n), "-w", str(int(timeout_s * 1000)), host]
    elif SISTEMA == "darwin":
        cmd = ["ping", "-c", str(n), "-i", "0.2", "-W", str(int(timeout_s * 1000)), host]
    else:
        cmd = ["ping", "-c", str(n), "-i", "0.2", "-W", str(max(1, int(timeout_s))), host]
    try:
        kw = {}
        if SISTEMA == "windows":
            kw["creationflags"] = 0x08000000
        proc = subprocess.run(cmd, capture_output=True, timeout=n * (timeout_s + 1) + 5, **kw)
        saida = proc.stdout.decode(errors="ignore") + proc.stderr.decode(errors="ignore")
    except FileNotFoundError:
        return tcp_ping(host, n=n, timeout_s=timeout_s)
    except subprocess.TimeoutExpired:
        return resumo_rtts([], n)
    r = resumo_rtts(parse_ping(saida), n)
    r["metodo"] = "icmp"
    return r


def tcp_ping(host, porta=443, n=10, timeout_s=1.0):
    rtts = []
    for _ in range(n):
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, porta), timeout=timeout_s):
                rtts.append((time.perf_counter() - t0) * 1000)
        except OSError:
            pass
        time.sleep(0.2)
    r = resumo_rtts(rtts, n)
    r["metodo"] = "tcp"
    return r


def dns_ms(nome="www.google.com"):
    t0 = time.perf_counter()
    try:
        socket.getaddrinfo(nome, 443)
    except OSError:
        return None
    return round((time.perf_counter() - t0) * 1000, 2)


def gateway_padrao():
    try:
        if SISTEMA == "windows":
            out = subprocess.run(["ipconfig"], capture_output=True, creationflags=0x08000000).stdout
            texto = out.decode("cp850", errors="ignore")
            for m in re.finditer(r"(?:Gateway Padr[ãa]o|Default Gateway)[ .]*:\s*([\d.]+)", texto):
                if m.group(1):
                    return m.group(1)
        elif SISTEMA == "darwin":
            out = subprocess.run(["route", "-n", "get", "default"], capture_output=True).stdout.decode()
            m = re.search(r"gateway:\s*([\d.]+)", out)
            return m.group(1) if m else None
        else:
            out = subprocess.run(["ip", "route"], capture_output=True).stdout.decode()
            m = re.search(r"default via ([\d.]+)", out)
            return m.group(1) if m else None
    except (FileNotFoundError, OSError):
        return None
    return None


def speedtest():
    try:
        import speedtest as st
    except ImportError:
        return None
    try:
        s = st.Speedtest(secure=True)
        s.get_best_server()
        down = s.download() / 1e6
        up = s.upload(pre_allocate=False) / 1e6
        res = s.results.dict()
        return {"down_mbps": round(down, 2), "up_mbps": round(up, 2),
                "ping_ms": round(res.get("ping", 0), 2),
                "servidor": f"{res['server'].get('sponsor', '')} - {res['server'].get('name', '')}"}
    except Exception as e:
        print(f"[speedtest] falhou: {e}")
        return None
