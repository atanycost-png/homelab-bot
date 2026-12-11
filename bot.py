"""Bot do homelab para o Discord (versão 2).

Comandos:
  /status            CPU, RAM, disco, temperatura e tempo ligado do NUC e da VPS
  /backup            resultado do último backup na nuvem
  /containers        todos os apps do NUC, com estado e memória
  /reiniciar <app>   reinicia um app (só o dono do bot pode usar)
  /adguard           consultas, bloqueios e domínios mais bloqueados
  /fotos             fotos, vídeos e espaço de cada pessoa no Immich
Tarefas automáticas:
  a cada 5 min       alertas de disco, temperatura, RAM e CPU
  todo dia, 07:00    relatório diário (backup + status)
  domingo, 20:00     resumo da semana
"""

import discord
from discord import app_commands
from discord.ext import tasks

import alertas
import config
import mensagens
import servicos


class HomelabBot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        servidor = discord.Object(id=config.GUILD_ID)
        self.tree.copy_global_to(guild=servidor)
        await self.tree.sync(guild=servidor)
        relatorio_diario.start()
        relatorio_semanal.start()
        verificar_alertas.start()

    async def on_ready(self):
        print(f"Conectado como {self.user} (id {self.user.id})", flush=True)

    async def canal(self):
        return self.get_channel(config.CHANNEL_ID) or await self.fetch_channel(config.CHANNEL_ID)


bot = HomelabBot()


# ---------------- comandos ----------------
@bot.tree.command(name="status", description="CPU, RAM, disco e temperatura do NUC e da VPS")
async def status(interaction: discord.Interaction):
    await interaction.response.defer()
    await interaction.followup.send(embed=await mensagens.status())


@bot.tree.command(name="backup", description="Resultado do último backup na nuvem")
async def backup(interaction: discord.Interaction):
    await interaction.response.send_message(embed=mensagens.backup())


@bot.tree.command(name="containers", description="Todos os apps do NUC, com estado e memória")
async def containers(interaction: discord.Interaction):
    await interaction.response.defer()
    await interaction.followup.send(embed=await mensagens.containers())


@bot.tree.command(name="adguard", description="Consultas e bloqueios do AdGuard Home")
async def adguard(interaction: discord.Interaction):
    await interaction.response.defer()
    await interaction.followup.send(embed=await mensagens.adguard())


@bot.tree.command(name="fotos", description="Fotos, vídeos e espaço no Immich")
async def fotos(interaction: discord.Interaction):
    await interaction.response.defer()
    await interaction.followup.send(embed=await mensagens.fotos())


# ---------------- /reiniciar ----------------
class Confirmacao(discord.ui.View):
    """Botões Sim/Cancelar que só o dono pode apertar."""

    def __init__(self, app: str):
        super().__init__(timeout=30)
        self.app = app

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != config.OWNER_ID:
            await interaction.response.send_message("Só o dono do bot pode confirmar.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Sim, reiniciar", style=discord.ButtonStyle.danger)
    async def sim(self, interaction: discord.Interaction, _botao: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(content=f"⏳ Reiniciando **{self.app}**...", view=None)
        ok, msg = await servicos.reiniciar(self.app)
        icone = "✅" if ok else "❌"
        await interaction.edit_original_response(content=f"{icone} **{self.app}**: {msg}")

    @discord.ui.button(label="Cancelar", style=discord.ButtonStyle.secondary)
    async def cancelar(self, interaction: discord.Interaction, _botao: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(content="Cancelado.", view=None)


@bot.tree.command(name="reiniciar", description="Reinicia um app do NUC (só o dono)")
@app_commands.describe(app="Nome do container")
async def reiniciar(interaction: discord.Interaction, app: str):
    if config.OWNER_ID is None or interaction.user.id != config.OWNER_ID:
        await interaction.response.send_message("Você não tem permissão para isso.", ephemeral=True)
        return
    if app in config.PROTEGIDOS:
        await interaction.response.send_message(f"**{app}** é protegido e não pode ser reiniciado por aqui.",
                                                ephemeral=True)
        return
    nomes = {c["nome"] for c in (await servicos.containers() or [])}
    if app not in nomes:
        await interaction.response.send_message(f"Não achei o container **{app}**.", ephemeral=True)
        return
    await interaction.response.send_message(f"Reiniciar **{app}**?", view=Confirmacao(app), ephemeral=True)


@reiniciar.autocomplete("app")
async def reiniciar_sugestoes(_interaction: discord.Interaction, atual: str):
    lista = await servicos.containers() or []
    return [app_commands.Choice(name=c["nome"], value=c["nome"])
            for c in lista
            if atual.lower() in c["nome"].lower() and c["nome"] not in config.PROTEGIDOS][:25]


# ---------------- tarefas automáticas ----------------
@tasks.loop(time=config.HORA_RELATORIO)
async def relatorio_diario():
    canal = await bot.canal()
    await canal.send(content="**Relatório diário do homelab**",
                     embeds=[mensagens.backup(), await mensagens.status()])


@tasks.loop(time=config.HORA_SEMANAL)
async def relatorio_semanal():
    if mensagens.agora().weekday() != config.DIA_SEMANAL:
        return
    canal = await bot.canal()
    await canal.send(embed=await mensagens.semanal())


@tasks.loop(minutes=config.MINUTOS_ALERTAS)
async def verificar_alertas():
    novos = await alertas.verificar()
    if novos:
        canal = await bot.canal()
        for i in range(0, len(novos), 10):  # o Discord aceita até 10 embeds por mensagem
            await canal.send(embeds=novos[i:i + 10])


@relatorio_diario.before_loop
@relatorio_semanal.before_loop
@verificar_alertas.before_loop
async def esperar_conexao():
    await bot.wait_until_ready()


if __name__ == "__main__":
    bot.run(config.TOKEN)
