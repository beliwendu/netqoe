"""Limiares de classificação do NetQoE."""

CLASSES = ["Excelente", "Bom", "Regular", "Ruim", "Indisponível"]

LIMIARES = {
    "rtt": [(50, "Excelente"), (100, "Bom"), (150, "Regular")],
    "jitter": [(10, "Excelente"), (20, "Bom"), (30, "Regular")],
    "loss": [(0.5, "Excelente"), (1.0, "Bom"), (2.5, "Regular")],
}

VEL_META_MEDIA = 0.80
VEL_META_INSTANTANEA = 0.40

APLICACOES = {
    "Videochamada (Meet/Zoom/Teams)": {"rtt": 150, "jitter": 30, "loss": 1.0},
    "Telefonia VoIP": {"rtt": 150, "jitter": 30, "loss": 1.0},
    "Maquininha / PIX / sistemas web": {"rtt": 300, "jitter": 100, "loss": 2.5},
    "Jogos online / acesso remoto": {"rtt": 60, "jitter": 15, "loss": 0.5},
    "Navegação e e-mail": {"rtt": 400, "jitter": 150, "loss": 5.0},
}

EVENTO_MIN_AMOSTRAS = 2
EVENTO_MAX_LACUNA = 300

PADRAO_ALVOS = ["1.1.1.1", "8.8.8.8"]
PADRAO_INTERVALO = 60
PADRAO_PINGS = 20
PADRAO_SPEEDTEST_MIN = 60
PADRAO_DNS_NOME = "www.google.com"
