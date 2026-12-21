import os
import discord
from discord import app_commands
from discord.ext import commands
from cogs import mod_utils as mu
from cogs.ia_chat import MOD_TODOS, CANAIS_MOD

IDS_AUTORIZADOS = {1304015449855361055, 1421693641184772147}

class VerificarProtecoes(commands.Cog):
    def __init__(self, bot): self.bot = bot

    @app_commands.command(name="verificar", description="Mostra o estado dos sistemas de proteção do bot.")
    @app_commands.guild_only()
    async def verificar(self, interaction):
        if interaction.user.id not in IDS_AUTORIZADOS:
            return await interaction.response.send_message("Sem autorização para usar este comando.", ephemeral=True)
        gid = interaction.guild_id
        auto, raid, nuke = mu.get_automod(gid), mu.get_antiraid(gid), mu.get_antinuke(gid)
        ia = self.bot.get_cog("IAChat")
        api = bool(ia and ia.http is not None)
        atividade = self.bot.get_cog("Atividade")
        filtros = [("Anti-spam", "anti_spam"), ("Anti-flood", "anti_flood"), ("Anti-links", "anti_links"),
                   ("Convites", "anti_convites"), ("Menções", "anti_mencoes"), ("Emojis", "anti_emojis"),
                   ("Phishing", "anti_phishing")]
        embed = discord.Embed(title="🛡️ Verificação das proteções", color=0x57F287, timestamp=discord.utils.utcnow())
        embed.add_field(name="AutoMod", value=(f"Sistema: {'✅ ligado' if auto.get('ativo') else '❌ desligado'}\n" +
            " • ".join(f"{n}: {'✅' if auto.get(k) else '❌'}" for n,k in filtros) +
            f"\nAção: `{auto.get('acao_padrao')}`"), inline=False)
        embed.add_field(name="Anti-Raid", value=(f"Sistema: {'✅ ligado' if raid.get('ativo') else '❌ desligado'}\n"
            f"Emergência: {'🚨 ligada' if raid.get('modo_emergencia') else 'desligada'}\n"
            f"Gatilho: {raid.get('limite_entradas')} entradas em {raid.get('janela_segundos')}s, conta suspeita abaixo de {raid.get('conta_nova_dias')} dias\nAção: `{raid.get('acao')}`"), inline=False)
        embed.add_field(name="Anti-Nuke", value=(f"Sistema: {'✅ ligado' if nuke.get('ativo') else '❌ desligado'}\n"
            f"Ação: `{nuke.get('acao')}` • Whitelist: {len(nuke.get('whitelist_ids', []))} usuário(s)"), inline=False)
        canais = 'todos os canais' if MOD_TODOS else ', '.join(f'<#{c}>' for c in sorted(CANAIS_MOD))
        embed.add_field(name="IA", value=(f"API Groq: {'✅ conectada' if api else '❌ indisponível'}\n"
            f"Revisão de mensagens: {'✅ ligada' if ia and ia.moderar and api else '❌ desligada'} ({canais})\n"
            f"Punição automática: {'✅ ligada' if ia and ia.punir and api else '❌ desligada'}\n"
            f"Pontuação por frases: {'✅ IA disponível' if atividade and api else '❌ IA indisponível'}"), inline=False)
        embed.set_footer(text="Ações dependem das permissões e da hierarquia do bot no Discord.")
        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(VerificarProtecoes(bot))
