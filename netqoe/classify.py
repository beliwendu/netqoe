"""Classificação de amostras e perfis de aplicação."""
from .config import CLASSES, LIMIARES, APLICACOES


def _classe_metrica(nome, valor):
    if valor is None:
        return "Excelente"
    for limite, classe in LIMIARES[nome]:
        if valor <= limite:
            return classe
    return "Ruim"


def classificar(rtt, jitter, loss):
    if loss is not None and loss >= 100:
        return "Indisponível"
    if rtt is None and (loss is None or loss >= 100):
        return "Indisponível"
    classes = [
        _classe_metrica("rtt", rtt),
        _classe_metrica("jitter", jitter),
        _classe_metrica("loss", loss),
    ]
    return max(classes, key=CLASSES.index)


def pontuacao(classe):
    return {"Excelente": 100, "Bom": 80, "Regular": 55, "Ruim": 25, "Indisponível": 0}[classe]


def apps_afetadas(rtt, jitter, loss):
    if loss is not None and loss >= 100:
        return list(APLICACOES)
    afetadas = []
    for app, lim in APLICACOES.items():
        if (rtt is not None and rtt > lim["rtt"]) or \
           (jitter is not None and jitter > lim["jitter"]) or \
           (loss is not None and loss > lim["loss"]):
            afetadas.append(app)
    return afetadas


def causa_provavel(gw_loss, net_loss, gw_rtt=None):
    if net_loss is None:
        return "desconhecida"
    if gw_loss is None:
        return "externa (gateway não medido)" if net_loss > 0 else "-"
    if gw_loss >= 50 or (gw_rtt is not None and gw_rtt > 50):
        return "rede local"
    return "conexão externa"
