# NetQoE — Monitoramento inteligente da qualidade da Internet (MVP)

Projeto final de **EC01033 – Empreendedorismo e Planos de Negócios (UFPA)** · Tema 1 · Gabrielle Nonato Dias

O NetQoE mede continuamente a qualidade da conexão de um local (latência, jitter, perda de pacotes,
disponibilidade, DNS e velocidade), classifica cada minuto como **Excelente / Bom / Regular / Ruim /
Indisponível**, separa problema da **rede local** de problema do **provedor**, diz **quais aplicações foram
prejudicadas** e gera um **relatório em linguagem simples** que o cliente pode anexar a um chamado.

## Requisitos

- Python 3.10 ou superior (Windows, Linux, macOS ou Raspberry Pi OS)
- `pip install -r requirements.txt` (Flask; `speedtest-cli` é opcional, só para teste de velocidade)

## Instalação

```bash
git clone <url-do-repositorio> netqoe && cd netqoe
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/mac: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q          # 8 testes devem passar
```

## Uso

### 1. Agente de coleta (deixar rodando no local monitorado)

```bash
python -m netqoe agente --site "Casa Gabs" --tipo residência --plano-down 300 --plano-up 150
```

| Opção | Padrão | O que faz |
|---|---|---|
| `--site` | obrigatório | nome do local |
| `--plano-down/--plano-up` | – | velocidade contratada (Mbps), para comparar com a meta da Anatel |
| `--intervalo` | 60 s | tempo entre medições |
| `--pings` | 20 | pacotes por destino por ciclo |
| `--alvos` | 1.1.1.1 8.8.8.8 | destinos na Internet (usa o melhor; só é "Indisponível" se nenhum responder) |
| `--speedtest-min` | 60 | minutos entre testes de velocidade (0 desliga; **em 4G use 0 ou 180**) |
| `--servidor/--token` | – | envia as medições para um servidor central (modo SaaS) |
| `--db` | netqoe.db | arquivo do banco SQLite |

No Windows também dá para dar dois cliques em `iniciar_agente.bat` (edite o nome do local antes).

**Alertas no Telegram (opcional):** defina `NETQOE_TELEGRAM_TOKEN` e `NETQOE_TELEGRAM_CHAT` antes de iniciar o agente.

### 2. Dashboard

```bash
python -m netqoe servidor            # abre em http://localhost:8000
```

- `/` dashboard (atualiza a cada 60 s)
- `/relatorio/<site>?horas=168` relatório resumido para imprimir/salvar em PDF
- `/export/<site>.csv` dados brutos
- `/api/...` API JSON (`sites`, `resumo`, `serie`, `alertas`, `ingest`)

### Duas redes com um computador só

O que precisa ser diferente é a **rede**, não o computador:

- **Opção A (mais simples):** rode o agente no Wi-Fi de casa por um período e depois conecte o mesmo
  notebook ao roteador do celular (4G) e rode com outro nome:
  `python -m netqoe agente --site "Notebook 4G" --speedtest-min 0`
- **Opção B (simultânea): celular Android com Termux**
  1. Instale o **Termux** pelo F-Droid (a versão da Play Store é antiga).
  2. No Termux: `pkg install python` e `termux-setup-storage`
  3. Copie a pasta `netqoe-mvp` para a pasta Download do celular e rode:
     `cp -r ~/storage/downloads/netqoe-mvp ~ && cd ~/netqoe-mvp`
  4. `termux-wake-lock` (impede o Android de pausar o Termux)
  5. `python -m netqoe agente --site "Celular 4G" --tipo "4G" --speedtest-min 0 --db celular.db`
  6. No fim, copie `celular.db` para o PC e junte (passo 3).
  O agente não precisa de nenhuma biblioteca extra, só do Python.

### 3. Juntar dados de duas redes

Cada computador grava o próprio `netqoe.db`. Para ver tudo num dashboard só:

```bash
python -m netqoe mesclar netqoe.db netqoe_notebook.db
```

### 4. Gerar figuras e números para o relatório (LaTeX)

```bash
python tools/analise.py --db netqoe.db --saida ../relatorio/resultados
```

Gera `fig_latencia_A.png`, `fig_latencia_B.png`, `fig_classes.png`, `fig_hora.png` e `resultados.tex`
(macros como `\NQAdisp`, `\NQBrtt`), que o relatório do Overleaf usa automaticamente.

### Dados coletados

`netqoe_final.db` contém as medições reais usadas no relatório: 205 medições na banda larga fixa
(06 a 08/12/2026) e 6 medições no 4G roteado pelo celular (09/12/2026). Para abrir:
`python -m netqoe servidor --db netqoe_final.db` (ou dois cliques em `abrir_dashboard.bat`).

## Arquitetura

```
 [Agente Python] --ICMP--> roteador (gateway)      rede local
        |        --ICMP--> 1.1.1.1 / 8.8.8.8       conexão externa
        |        --DNS / speedtest
        v
 [SQLite netqoe.db] <--- (opcional) POST /api/ingest de agentes remotos
        |
 [analytics.py] classificação · eventos · causa · apps afetadas · resumo
        |
 [Flask server.py] --> dashboard.html (Chart.js) · relatorio.html · CSV · API JSON
```

| Módulo | Responsabilidade |
|---|---|
| `netqoe/probes.py` | ping (Windows PT/EN, Linux, macOS), fallback TCP, gateway, DNS, speedtest |
| `netqoe/classify.py` | classes de qualidade, aplicações afetadas, causa provável |
| `netqoe/config.py` | limiares (ITU-T G.114, Y.1541, Anatel) e perfis de aplicação |
| `netqoe/agent.py` | laço de coleta, alertas (máquina de estados), envio ao servidor |
| `netqoe/analytics.py` | indicadores, percentis, eventos de degradação, resumo |
| `netqoe/db.py` | esquema SQLite, inserção, mescla de bancos |
| `netqoe/server.py` | dashboard, relatório, CSV, API e ingestão |
| `tools/analise.py` | figuras e macros LaTeX para o relatório |

### Banco de dados

- `sites(id, nome, tipo, plano_down, plano_up, demo, criado_em)`
- `amostras(site_id, ts, ts_local, alvo, metodo, rtt_avg, rtt_min, rtt_max, jitter, loss, gw_rtt, gw_loss, dns_ms, classe)`
- `velocidades(site_id, ts, ts_local, down_mbps, up_mbps, ping_ms, servidor)`
- `alertas(site_id, ts, ts_local, severidade, mensagem)`

### Classificação (pior métrica define a classe)

| Classe | Latência (RTT) | Jitter | Perda |
|---|---|---|---|
| Excelente | ≤ 50 ms | ≤ 10 ms | ≤ 0,5 % |
| Bom | ≤ 100 ms | ≤ 20 ms | ≤ 1 % |
| Regular | ≤ 150 ms | ≤ 30 ms | ≤ 2,5 % |
| Ruim | acima | acima | acima |
| Indisponível | nenhum destino respondeu | | |

Evento de degradação = 2 ou mais medições seguidas Ruim/Indisponível. Causa provável = "rede local" se
o roteador também perde pacotes (≥ 50 %) ou responde com mais de 50 ms; senão "conexão externa".

## Limitações conhecidas

- ICMP pode ser despriorizado por roteadores: a latência medida é uma aproximação da experiência real.
- Com 20 pacotes por minuto a perda tem resolução de 5 %; perdas muito pequenas não aparecem.
- Teste de velocidade consome dados e satura o link por alguns segundos (por isso é espaçado).
- Não mede Wi-Fi de cada dispositivo, só do computador onde o agente roda.

## Licença

Código acadêmico. Chart.js (MIT) incluído em `netqoe/static/`.
