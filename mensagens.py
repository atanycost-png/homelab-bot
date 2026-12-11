"""Monta as mensagens (embeds) que o bot manda no Discord."""

import datetime

import discord

import config
import servicos

VERDE = discord.Colour.green()
VERMELHO = discord.Colour.red()
LARANJA = discord.Colour.orange()
AZUL = discord.Colour.blue()


def pct(v):
    return "?" if v is None else f"{v:.0f}%"


def tamanho(bytes_):
    for unidade in ["B", "KB", "MB", "GB", "TB"]:
        if bytes_ < 1024 or unidade == "TB":
            return f"{bytes_:.1f} {unidade}" if unidade != "B" else f"{bytes_} B"
        bytes_ /= 1024


def numero(n):
    return f"{n:,}".replace(",", ".")


def tempo(segundos):
    if segundos is None:
        return "?"
    dias, resto = divmod(int(segundos), 86400)
    horas, resto = divmod(resto, 3600)
    if dias:
        return f"{dias}d {horas}h"
    if horas:
        return f"{horas}h {resto // 60}min"
    return f"{resto // 60}min"


def agora():
    return datetime.datetime.now(config.FUSO)


def indisponivel(titulo, motivo):
    return discord.Embed(title=titulo, description=motivo, colour=LARANJA)


# ---------- /status ----------
async def status():
    embed = discord.Embed(title="Status do homelab", timestamp=agora())
    tudo_ok = True
    for job, nome in config.SERVIDORES.items():
        v = await servicos.metricas(servicos.CONSULTAS_STATUS, job)
        if v["up"] != 1:
            tudo_ok = False
            embed.add_field(name=f"🔴 {nome}", value="Fora do ar ou sem métricas", inline=False)
            continue
        linha2 = f"**Ligado há:** {tempo(v['uptime'])}"
        if v["temp"] is not None:
            linha2 += f"   **Temp.:** {v['temp']:.0f} °C"
        embed.add_field(
            name=f"🟢 {nome}",
            value=f"**CPU:** {pct(v['cpu'])}   **RAM:** {pct(v['ram'])}   "
                  f"**Disco:** {pct(v['disco'])}\n{linha2}",
            inline=False)
    embed.colour = VERDE if tudo_ok else VERMELHO
    return embed


# ---------- /backup ----------
def backup():
    info = servicos.ultimo_backup()
    if info is None:
        return indisponivel("Backup na nuvem", "Não encontrei o log do backup.")
    if info["ok"]:
        titulo, cor = "✅ Backup na nuvem OK", VERDE
    elif not info["terminou"]:
        titulo, cor = "⏳ Backup em andamento", AZUL
    else:
        titulo, cor = "❌ Backup na nuvem FALHOU", VERMELHO
    embed = discord.Embed(title=titulo, colour=cor)
    embed.add_field(name="Início", value=info["inicio"], inline=False)
    if info["arquivos"]:
        embed.add_field(name="Arquivos", value=f"{info['arquivos']} ({info['total']})")
        embed.add_field(name="Enviado", value=info["enviado"] or "?")
        embed.add_field(name="Duração", value=info["duracao"])
    return embed


# ---------- /containers ----------
async def containers():
    lista = await servicos.containers()
    if lista is None:
        return indisponivel("Containers", "Não consegui falar com o Docker (socket-proxy).")
    rodando = sum(c["estado"] == "running" for c in lista)
    linhas = []
    for c in lista:
        icone = {"running": "🟢", "restarting": "🟡"}.get(c["estado"], "🔴")
        mem = f" · {c['memoria_mb']:.0f} MB" if c["memoria_mb"] is not None else ""
        linhas.append(f"{icone} **{c['nome']}** — {c['status']}{mem}")
    total_mem = sum(c["memoria_mb"] or 0 for c in lista)
    embed = discord.Embed(
        title=f"Containers: {rodando} de {len(lista)} rodando",
        description="\n".join(linhas)[:4000],
        colour=VERDE if rodando == len(lista) else LARANJA,
        timestamp=agora())
    embed.set_footer(text=f"Memória total dos containers: {total_mem / 1024:.1f} GB")
    return embed


# ---------- /adguard ----------
async def adguard():
    d = await servicos.adguard()
    if d is None:
        return indisponivel("AdGuard Home",
                            "Sem dados. Confira ADGUARD_USER e ADGUARD_PASS no .env.")
    periodo = f"últimas {d['periodo']}" if d["periodo"] else "período atual"
    embed = discord.Embed(title="🛡️ AdGuard Home", description=f"Estatísticas das {periodo}",
                          colour=VERDE, timestamp=agora())
    embed.add_field(name="Consultas", value=numero(d["consultas"]))
    embed.add_field(name="Bloqueadas", value=f"{numero(d['bloqueadas'])} ({d['porcentagem']:.1f}%)")
    embed.add_field(name="Tempo médio", value=f"{d['tempo_ms']:.0f} ms")
    if d["top"]:
        embed.add_field(name="Mais bloqueados",
                        value="\n".join(f"`{dom}` — {numero(q)}" for dom, q in d["top"]),
                        inline=False)
    if d["clientes"]:
        embed.add_field(name="Aparelhos que mais consultam",
                        value="\n".join(f"`{cli}` — {numero(q)}" for cli, q in d["clientes"]),
                        inline=False)
    return embed


# ---------- /fotos ----------
async def fotos():
    d = await servicos.immich()
    if d is None:
        return indisponivel("Immich", "Sem dados. Confira IMMICH_API_KEY no .env.")
    embed = discord.Embed(title="📷 Immich", colour=VERDE, timestamp=agora())
    embed.add_field(name="Fotos", value=numero(d["fotos"]))
    embed.add_field(name="Vídeos", value=numero(d["videos"]))
    embed.add_field(name="Espaço", value=tamanho(d["uso"]))
    for u in d["usuarios"]:
        embed.add_field(
            name=f"👤 {u['nome']}",
            value=f"{numero(u['fotos'])} fotos · {numero(u['videos'])} vídeos · {tamanho(u['uso'])}",
            inline=False)
    return embed


# ---------- relatório semanal ----------
async def semanal():
    embed = discord.Embed(title="📊 Resumo da semana", colour=AZUL, timestamp=agora())
    for job, nome in config.SERVIDORES.items():
        v = await servicos.metricas(servicos.CONSULTAS_SEMANA, job)
        disp = v["disponibilidade"]
        disp_txt = "?" if disp is None else f"{disp:.2f}%"
        embed.add_field(
            name=nome,
            value=(f"**Disponibilidade:** {disp_txt}\n"
                   f"**CPU:** média {pct(v['cpu_media'])}, pico {pct(v['cpu_pico'])}\n"
                   f"**RAM média:** {pct(v['ram_media'])}   **Disco:** {pct(v['disco'])}"),
            inline=False)
    backups = servicos.contar_backups_semana()
    if backups:
        ok, falhas = backups
        embed.add_field(name="Backups na nuvem",
                        value=f"{ok} OK" + (f", {falhas} com problema" if falhas else ""))
    ad = await servicos.adguard()
    if ad:
        embed.add_field(name="AdGuard",
                        value=f"{numero(ad['bloqueadas'])} bloqueios ({ad['porcentagem']:.1f}%)"
                              + (f" nas últimas {ad['periodo']}" if ad["periodo"] else ""))
    im = await servicos.immich()
    if im:
        embed.add_field(name="Immich",
                        value=f"{numero(im['fotos'])} fotos · {numero(im['videos'])} vídeos · {tamanho(im['uso'])}")
    return embed
