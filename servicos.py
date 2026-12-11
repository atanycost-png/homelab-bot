"""Conversa com as APIs do homelab: Prometheus, Docker, AdGuard e Immich.

Todas as funções devolvem None (ou lista vazia) se o serviço não responder,
para o bot nunca travar por causa de um app fora do ar.
"""

import asyncio
import re

import aiohttp

import config

TIMEOUT = aiohttp.ClientTimeout(total=15)


# ---------------- Prometheus ----------------
async def prom(sessao, consulta):
    """Primeiro valor de uma consulta PromQL, ou None."""
    try:
        async with sessao.get(f"{config.PROMETHEUS_URL}/api/v1/query",
                              params={"query": consulta}, timeout=TIMEOUT) as r:
            dados = await r.json()
        resultado = dados.get("data", {}).get("result", [])
        return float(resultado[0]["value"][1]) if resultado else None
    except Exception:
        return None


CPU = '100 - avg(rate(node_cpu_seconds_total{{job="{j}",mode="idle"}}[{janela}])) * 100'
RAM = '(1 - node_memory_MemAvailable_bytes{{job="{j}"}} / node_memory_MemTotal_bytes{{job="{j}"}}) * 100'
DISCO = ('(1 - node_filesystem_avail_bytes{{job="{j}",mountpoint="/"}}'
         ' / node_filesystem_size_bytes{{job="{j}",mountpoint="/"}}) * 100')
TEMP = 'max(node_hwmon_temp_celsius{{job="{j}"}})'

CONSULTAS_STATUS = {
    "up": 'up{{job="{j}"}}',
    "cpu": CPU.replace("{janela}", "5m"),
    "ram": RAM,
    "disco": DISCO,
    "temp": TEMP,
    "uptime": 'time() - node_boot_time_seconds{{job="{j}"}}',
}

CONSULTAS_ALERTA = {
    "disco": DISCO,
    "temp": TEMP,
    "ram": "avg_over_time((" + RAM + ")[15m:1m])",
    "cpu": CPU.replace("{janela}", "15m"),
}

CONSULTAS_SEMANA = {
    "disponibilidade": 'avg_over_time(up{{job="{j}"}}[7d]) * 100',
    "cpu_media": CPU.replace("{janela}", "7d"),
    "cpu_pico": "max_over_time((" + CPU.replace("{janela}", "5m") + ")[7d:30m])",
    "ram_media": "avg_over_time((" + RAM + ")[7d:30m])",
    "disco": DISCO,
}


async def metricas(consultas, job):
    async with aiohttp.ClientSession() as s:
        valores = await asyncio.gather(*(prom(s, q.format(j=job)) for q in consultas.values()))
    return dict(zip(consultas.keys(), valores))


# ---------------- Docker (via socket-proxy) ----------------
async def containers():
    """Lista [{nome, estado, status, memoria_mb}] de todos os containers."""
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{config.DOCKER_URL}/containers/json",
                             params={"all": "1"}, timeout=TIMEOUT) as r:
                lista = await r.json()

            async def memoria(c):
                if c.get("State") != "running":
                    return None
                try:
                    async with s.get(f"{config.DOCKER_URL}/containers/{c['Id']}/stats",
                                     params={"stream": "false", "one-shot": "true"},
                                     timeout=TIMEOUT) as r:
                        st = await r.json()
                    mem = st.get("memory_stats", {})
                    uso = mem.get("usage", 0) - mem.get("stats", {}).get("inactive_file", 0)
                    return uso / 1024 / 1024
                except Exception:
                    return None

            memorias = await asyncio.gather(*(memoria(c) for c in lista))
    except Exception:
        return None
    saida = [{
        "nome": c["Names"][0].lstrip("/"),
        "estado": c.get("State", "?"),
        "status": traduzir_status(c.get("Status", "")),
        "memoria_mb": m,
    } for c, m in zip(lista, memorias)]
    return sorted(saida, key=lambda c: c["nome"])


def traduzir_status(texto):
    """'Up 3 hours (healthy)' -> 'ligado há 3 horas (saudável)'."""
    trocas = [("Up ", "ligado há "), ("Exited", "parado"), ("Restarting", "reiniciando"),
              ("(healthy)", "(saudável)"), ("(unhealthy)", "(com problema)"),
              ("Less than a second", "menos de 1 s"), ("About a minute", "1 minuto"),
              ("About an hour", "1 hora"), (" ago", " atrás"),
              ("seconds", "segundos"), ("minutes", "minutos"), ("hours", "horas"),
              ("days", "dias"), ("weeks", "semanas"), ("months", "meses")]
    texto = re.sub(r"Exited \(\d+\)", "Exited", texto)
    for a, b in trocas:
        texto = texto.replace(a, b)
    return texto


async def reiniciar(nome):
    """Reinicia um container. Devolve (ok, mensagem)."""
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(f"{config.DOCKER_URL}/containers/{nome}/restart",
                              params={"t": "15"},
                              timeout=aiohttp.ClientTimeout(total=90)) as r:
                if r.status == 204:
                    return True, "reiniciado"
                return False, f"o Docker respondeu {r.status}: {(await r.text())[:200]}"
    except Exception as erro:
        return False, f"não consegui falar com o Docker ({erro.__class__.__name__})"


# ---------------- AdGuard Home ----------------
async def adguard():
    if not config.ADGUARD_USER:
        return None
    try:
        auth = aiohttp.BasicAuth(config.ADGUARD_USER, config.ADGUARD_PASS)
        async with aiohttp.ClientSession(auth=auth) as s:
            async with s.get(f"{config.ADGUARD_URL}/control/stats", timeout=TIMEOUT) as r:
                if r.status != 200:
                    return None
                d = await r.json()
    except Exception:
        return None
    consultas = d.get("num_dns_queries", 0)
    bloqueadas = d.get("num_blocked_filtering", 0)
    unidades = len(d.get("dns_queries", [])) or None
    periodo = None
    if unidades:
        periodo = f"{unidades} horas" if d.get("time_units") == "hours" else f"{unidades} dias"
    top = []
    for item in d.get("top_blocked_domains", [])[:5]:
        for dominio, qtd in item.items():
            top.append((dominio, qtd))
    clientes = []
    for item in d.get("top_clients", [])[:3]:
        for cliente, qtd in item.items():
            clientes.append((cliente, qtd))
    return {
        "consultas": consultas,
        "bloqueadas": bloqueadas,
        "porcentagem": (bloqueadas / consultas * 100) if consultas else 0,
        "tempo_ms": d.get("avg_processing_time", 0) * 1000,
        "periodo": periodo,
        "top": top,
        "clientes": clientes,
    }


# ---------------- Immich ----------------
async def immich():
    if not config.IMMICH_API_KEY:
        return None
    try:
        async with aiohttp.ClientSession(headers={"x-api-key": config.IMMICH_API_KEY}) as s:
            async with s.get(f"{config.IMMICH_URL}/api/server/statistics", timeout=TIMEOUT) as r:
                if r.status != 200:
                    return None
                d = await r.json()
    except Exception:
        return None
    usuarios = [{
        "nome": u.get("userName") or u.get("userId", "?"),
        "fotos": u.get("photos", 0),
        "videos": u.get("videos", 0),
        "uso": u.get("usage", 0),
    } for u in d.get("usageByUser", [])]
    return {
        "fotos": d.get("photos", 0),
        "videos": d.get("videos", 0),
        "uso": d.get("usage", 0),
        "usuarios": sorted(usuarios, key=lambda u: -u["uso"]),
    }


# ---------------- backup (log do restic) ----------------
def ultimo_backup():
    try:
        with open(config.BACKUP_LOG, encoding="utf-8", errors="replace") as f:
            texto = f.read()
    except FileNotFoundError:
        return None
    blocos = texto.split("===== ")
    if len(blocos) < 2:
        return None
    bloco = blocos[-1]
    enviado = re.search(r"Added to the repository: (.+)", bloco)
    processado = re.search(r"processed (\d+) files, ([\d.]+ \w+) in ([\d:]+)", bloco)
    return {
        "inicio": bloco.splitlines()[0].replace("=", "").strip(),
        "ok": "backup nuvem ok" in bloco,
        "terminou": "backup nuvem ok" in bloco or "Fatal" in bloco,
        "enviado": enviado.group(1).strip() if enviado else None,
        "arquivos": processado.group(1) if processado else None,
        "total": processado.group(2) if processado else None,
        "duracao": processado.group(3) if processado else None,
    }


def contar_backups_semana():
    """Quantos backups terminaram OK / com erro no log (últimas 7 execuções)."""
    try:
        with open(config.BACKUP_LOG, encoding="utf-8", errors="replace") as f:
            blocos = f.read().split("===== ")[1:]
    except FileNotFoundError:
        return None
    ultimos = blocos[-7:]
    ok = sum("backup nuvem ok" in b for b in ultimos)
    return ok, len(ultimos) - ok
