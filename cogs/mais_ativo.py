import discord
from discord.ext import commands, tasks
from datetime import datetime, timedelta, timezone

from cogs.json_store import ler_json, salvar_json


CANAL_RANKING_ID = 1533186035364921464

BR_TZ = timezone(timedelta(hours=-3))

DATA_PATH = "data/atividade_diaria.json"
CONTROLE_PATH = "data/atividade_diaria_controle.json"
VOZ_PATH = "data/atividade_diaria_voz.json"

DIAS_PARA_MANTER = 60


def _hoje_str() -> str:
    return datetime.now(BR_TZ).strftime("%Y-%m-%d")


def _ontem_str() -> str:
    return (datetime.now(BR_TZ) - timedelta(days=1)).strftime("%Y-%m-%d")


def _ler_dados() -> dict:
    return ler_json(DATA_PATH, dict)


def _salvar_dados(dados: dict):
    salvar_json(DATA_PATH, dados)


def _ler_controle() -> dict:
    return ler_json(CONTROLE_PATH, dict)


def _salvar_controle(dados: dict):
    salvar_json(CONTROLE_PATH, dados)


class MaisAtivo(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.dados = _ler_dados()
        self.voz_dados = ler_json(VOZ_PATH, dict)
        self.verificar_virada_dia.start()

    def cog_unload(self):
        self.verificar_virada_dia.cancel()


    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return

        dia = _hoje_str()
        registro_dia = self.dados.setdefault(dia, {})
        sid = str(message.author.id)
        registro_dia[sid] = registro_dia.get(sid, 0) + 1
        _salvar_dados(self.dados)


        if len(self.dados) > DIAS_PARA_MANTER:
            for antigo in sorted(self.dados.keys())[:-DIAS_PARA_MANTER]:
                del self.dados[antigo]
            _salvar_dados(self.dados)


    def registrar_voz(self, user_id, inicio, fim):
        inicio = inicio.astimezone(BR_TZ)
        fim = fim.astimezone(BR_TZ)
        while inicio < fim:
            meia_noite = (inicio + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            limite = min(fim, meia_noite)
            dia = self.voz_dados.setdefault(inicio.strftime("%Y-%m-%d"), {})
            chave = str(user_id)
            dia[chave] = dia.get(chave, 0) + (limite - inicio).total_seconds()
            inicio = limite
        for antigo in sorted(self.voz_dados)[:-DIAS_PARA_MANTER]:
            del self.voz_dados[antigo]
        salvar_json(VOZ_PATH, self.voz_dados)

    async def _anunciar_mais_ativo(self, guild: discord.Guild, dia: str, apagar_apos: bool = False):
        from cogs.atividade import PONTOS_POR_MENSAGEM, SEGUNDOS_POR_PONTO_CALL
        mensagens = self.dados.get(dia, {})
        voz = self.voz_dados.get(dia, {})
        registro_dia = {
            uid: mensagens.get(uid, 0) * PONTOS_POR_MENSAGEM + int(voz.get(uid, 0) // SEGUNDOS_POR_PONTO_CALL)
            for uid in mensagens.keys() | voz.keys()
        }
        registro_dia = {uid: pontos for uid, pontos in registro_dia.items() if pontos > 0}
        if not registro_dia:
            print(f"[MAIS_ATIVO] ℹ️ Ninguém mandou mensagem em {dia}, nada pra anunciar.")
            return

        canal = self.bot.get_channel(CANAL_RANKING_ID)
        if canal is None:
            print(f"[MAIS_ATIVO] ⚠️ Canal {CANAL_RANKING_ID} não encontrado.")
            return

        controle = _ler_controle()

        ranking = sorted(registro_dia.items(), key=lambda par: par[1], reverse=True)
        top_id_str, top_qtd = ranking[0]

        top_membro = guild.get_member(int(top_id_str))
        if top_membro is None:
            try:
                top_membro = await self.bot.fetch_user(int(top_id_str))
            except discord.HTTPException:
                top_membro = None

        data_formatada = datetime.strptime(dia, "%Y-%m-%d").strftime("%d/%m/%Y")

        linhas = []
        for i, (uid_str, qtd) in enumerate(ranking[:5], start=1):
            membro = guild.get_member(int(uid_str))
            nome = membro.display_name if membro else f"<@{uid_str}>"
            medalha = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, "▫️")
            linhas.append(f"{medalha} **{nome}** — `{qtd}` pontos")

        embed = discord.Embed(
            title="🏆 Pontuação do Dia",
            description=(
                f"No dia **{data_formatada}**, quem fez mais pontos foi "
                f"{top_membro.mention if top_membro else f'<@{top_id_str}>'} "
                f"com **{top_qtd}** pontos! 🎉"
            ),
            color=0xFEE75C,
            timestamp=datetime.now(timezone.utc),
        )
        if len(ranking) > 1:
            embed.add_field(name="🏆 Top 5 do dia", value="\n".join(linhas), inline=False)
        if top_membro is not None:
            embed.set_thumbnail(url=top_membro.display_avatar.url)
        embed.set_footer(text="Pontos de mensagens e tempo de call válido.")

        try:
            ultima_id = controle.get("ultima_mensagem_id")
            if ultima_id:
                try:
                    antiga = await canal.fetch_message(ultima_id)
                    await antiga.delete()
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass

            nova = await canal.send(embed=embed)
            controle["ultima_mensagem_id"] = nova.id
            _salvar_controle(controle)
            print(f"[MAIS_ATIVO] ✅ Anunciado usuário mais ativo de {dia}: {top_membro} ({top_qtd} msgs).")

            # Mantém os dados para consultas e reanúncios.
        except discord.HTTPException as e:
            print(f"[MAIS_ATIVO] ⚠️ Erro ao anunciar usuário mais ativo: {e}")


    @tasks.loop(minutes=1)
    async def verificar_virada_dia(self):
        await self.bot.wait_until_ready()
        ontem = _ontem_str()

        controle = _ler_controle()
        if controle.get("ultimo_dia_anunciado") == ontem:
            return


        canal = self.bot.get_channel(CANAL_RANKING_ID)
        if canal is None:
            print(f"[MAIS_ATIVO] ⚠️ Canal {CANAL_RANKING_ID} não encontrado.")
            return

        try:
            await self._anunciar_mais_ativo(canal.guild, ontem, apagar_apos=True)
        except Exception as e:
            print(f"[MAIS_ATIVO] ⚠️ Erro ao anunciar em {canal.guild}: {e}")

        controle["ultimo_dia_anunciado"] = ontem
        _salvar_controle(controle)

    @verificar_virada_dia.before_loop
    async def antes_verificar(self):
        await self.bot.wait_until_ready()


    @commands.command(name="mais-ativo")
    @commands.has_permissions(administrator=True)
    async def mais_ativo_manual(self, ctx: commands.Context, quando: str = "ontem"):
        eh_hoje = quando.strip().lower() == "hoje"
        dia = _hoje_str() if eh_hoje else _ontem_str()
        # só apaga os dados do dia se não for "hoje" (hoje ainda tá em andamento)
        await self._anunciar_mais_ativo(ctx.guild, dia, apagar_apos=not eh_hoje)
        await ctx.send(f"✅ Ranking de `{dia}` verificado (veja o canal de jogadores).", delete_after=6)

    @mais_ativo_manual.error
    async def mais_ativo_manual_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ Apenas **Administradores** podem usar este comando.", delete_after=5)


async def setup(bot: commands.Bot):
    await bot.add_cog(MaisAtivo(bot))
