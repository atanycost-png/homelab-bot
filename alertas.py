"""Alertas automáticos: avisa ANTES de algo cair (disco, temperatura, RAM, CPU).

Cada alerta só é mandado uma vez quando o limite é passado, e um aviso de
"normalizado" quando volta abaixo do limite com uma folga, para não virar spam.
"""

import discord

import config
import servicos

FOLGA = 5  # precisa cair 5 pontos abaixo do limite para considerar normalizado

REGRAS = {
    # métrica: (limite, unidade, título do alerta, título quando normaliza)
    "disco": (lambda: config.LIMITE_DISCO, "%", "Disco quase cheio", "Disco normalizado"),
    "temp": (lambda: config.LIMITE_TEMP, " °C", "Temperatura alta", "Temperatura normalizada"),
    "ram": (lambda: config.LIMITE_RAM, "%", "RAM alta há 15 minutos", "RAM normalizada"),
    "cpu": (lambda: config.LIMITE_CPU, "%", "CPU alta há 15 minutos", "CPU normalizada"),
}

# (job, métrica) -> True se o alerta está ativo
_ativos: dict[tuple[str, str], bool] = {}


async def verificar():
    """Devolve a lista de embeds a mandar (pode ser vazia)."""
    mensagens = []
    for job, nome in config.SERVIDORES.items():
        valores = await servicos.metricas(servicos.CONSULTAS_ALERTA, job)
        for metrica, valor in valores.items():
            if valor is None:
                continue
            limite_fn, unidade, descricao, normal = REGRAS[metrica]
            limite = limite_fn()
            chave = (job, metrica)
            ativo = _ativos.get(chave, False)
            if not ativo and valor >= limite:
                _ativos[chave] = True
                mensagens.append(discord.Embed(
                    title=f"⚠️ {nome}: {descricao}",
                    description=f"Agora em **{valor:.0f}{unidade}** (limite {limite}{unidade}).",
                    colour=discord.Colour.red()))
            elif ativo and valor < limite - FOLGA:
                _ativos[chave] = False
                mensagens.append(discord.Embed(
                    title=f"✅ {nome}: {normal}",
                    description=f"Voltou para **{valor:.0f}{unidade}**.",
                    colour=discord.Colour.green()))
    return mensagens
