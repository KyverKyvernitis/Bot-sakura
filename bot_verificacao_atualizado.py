import datetime
import json
import logging
import os
import threading
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
TOKEN = os.getenv("TOKEN")
PORT = int(os.getenv("PORT", "10000"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("bot_verificacao")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)
user_messages = defaultdict(list)


def load_config() -> dict:
    default = {
        "canal_verificacao": None,
        "cargo_verificado": None,
    }

    env_channel = os.getenv("VERIFY_CHANNEL_ID")
    env_role = os.getenv("VERIFIED_ROLE_ID")

    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                default.update(data)
        except Exception as exc:
            logger.warning("Não foi possível ler config.json: %s", exc)

    if env_channel:
        try:
            default["canal_verificacao"] = int(env_channel)
        except ValueError:
            logger.warning("VERIFY_CHANNEL_ID inválido: %s", env_channel)

    if env_role:
        try:
            default["cargo_verificado"] = int(env_role)
        except ValueError:
            logger.warning("VERIFIED_ROLE_ID inválido: %s", env_role)

    return default


def save_config() -> None:
    try:
        CONFIG_PATH.write_text(
            json.dumps(config, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Não foi possível salvar config.json: %s", exc)


config = load_config()


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in {"/", "/health", "/healthz"}:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"ok")
            return

        self.send_response(404)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"not found")

    def do_HEAD(self):
        if self.path in {"/", "/health", "/healthz"}:
            self.send_response(200)
        else:
            self.send_response(404)
        self.end_headers()

    def log_message(self, fmt, *args):
        logger.info("healthcheck | %s - %s", self.address_string(), fmt % args)


def start_healthcheck_server() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), HealthHandler)
    logger.info("Healthcheck online em 0.0.0.0:%s", PORT)
    server.serve_forever()


class Painel(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Iniciar Verificação",
        style=discord.ButtonStyle.primary,
        emoji="📝",
        custom_id="verificacao:abrir_formulario",
    )
    async def verificar(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not config.get("canal_verificacao") or not config.get("cargo_verificado"):
            return await interaction.response.send_message(
                "⚠️ O sistema ainda não foi configurado. Use `/configurar` primeiro.",
                ephemeral=True,
            )

        await interaction.response.send_modal(Formulario())


class Formulario(discord.ui.Modal, title="📋 Formulário de Verificação"):
    nome = discord.ui.TextInput(label="Seu nome", placeholder="Digite aqui...")
    idade = discord.ui.TextInput(label="Sua idade", placeholder="Ex: 18")
    motivo = discord.ui.TextInput(
        label="Por que quer entrar?",
        style=discord.TextStyle.long,
    )

    async def on_submit(self, interaction: discord.Interaction):
        canal_id = config.get("canal_verificacao")
        cargo_id = config.get("cargo_verificado")

        if not canal_id or not cargo_id:
            return await interaction.response.send_message(
                "⚠️ O sistema ainda não foi configurado. Use `/configurar` primeiro.",
                ephemeral=True,
            )

        canal = bot.get_channel(canal_id)
        if canal is None:
            try:
                canal = await bot.fetch_channel(canal_id)
            except Exception:
                canal = None

        if canal is None:
            return await interaction.response.send_message(
                "❌ Não encontrei o canal de verificação configurado.",
                ephemeral=True,
            )

        embed = discord.Embed(
            title="📥 Nova Solicitação",
            color=discord.Color.gold(),
            timestamp=discord.utils.utcnow(),
        )

        avatar = interaction.user.display_avatar.url
        embed.set_thumbnail(url=avatar)
        embed.add_field(name="👤 Usuário", value=interaction.user.mention, inline=False)
        embed.add_field(name="📛 Nome", value=self.nome.value, inline=False)
        embed.add_field(name="🎂 Idade", value=self.idade.value, inline=False)
        embed.add_field(name="📝 Motivo", value=self.motivo.value, inline=False)
        embed.set_footer(text="Sistema de Verificação")

        view = discord.ui.View(timeout=None)

        async def aprovar(inter: discord.Interaction):
            if not inter.user.guild_permissions.manage_roles:
                return await inter.response.send_message("❌ Sem permissão.", ephemeral=True)

            cargo = inter.guild.get_role(cargo_id)
            membro = inter.guild.get_member(interaction.user.id)

            if cargo is None or membro is None:
                return await inter.response.send_message(
                    "❌ Não consegui encontrar o cargo ou o membro.",
                    ephemeral=True,
                )

            try:
                await membro.add_roles(cargo, reason=f"Aprovado por {inter.user}")
            except discord.Forbidden:
                return await inter.response.send_message(
                    "❌ Não tenho permissão para dar esse cargo.",
                    ephemeral=True,
                )

            try:
                await interaction.user.send("✅ Você foi aprovado! Bem-vindo 🎉")
            except Exception:
                logger.info("Não foi possível enviar DM de aprovação para %s", interaction.user)

            await inter.response.edit_message(content="✅ Aprovado", embed=None, view=None)

        async def rejeitar(inter: discord.Interaction):
            if not inter.user.guild_permissions.manage_roles:
                return await inter.response.send_message("❌ Sem permissão.", ephemeral=True)

            try:
                await interaction.user.send("❌ Sua solicitação foi rejeitada.")
            except Exception:
                logger.info("Não foi possível enviar DM de rejeição para %s", interaction.user)

            await inter.response.edit_message(content="❌ Rejeitado", embed=None, view=None)

        b1 = discord.ui.Button(label="Aprovar", style=discord.ButtonStyle.success, emoji="✅")
        b2 = discord.ui.Button(label="Rejeitar", style=discord.ButtonStyle.danger, emoji="❌")
        b1.callback = aprovar
        b2.callback = rejeitar
        view.add_item(b1)
        view.add_item(b2)

        await canal.send(embed=embed, view=view)
        await interaction.response.send_message(
            "✅ Sua solicitação foi enviada para análise!",
            ephemeral=True,
        )


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    msgs = user_messages[message.author.id]
    msgs.append(message.content)

    if len(msgs) > 5:
        msgs.pop(0)

    if msgs.count(message.content) >= 3:
        try:
            until = discord.utils.utcnow() + datetime.timedelta(seconds=10)
            await message.author.timeout(until, reason="Spam detectado automaticamente")

            embed = discord.Embed(
                title="🚫 Spam Detectado",
                description=f"{message.author.mention} foi silenciado por spam.",
                color=discord.Color.red(),
            )
            await message.channel.send(embed=embed)
        except Exception as exc:
            logger.warning("Falha ao aplicar timeout por spam: %s", exc)

    await bot.process_commands(message)


@bot.tree.command(name="configurar", description="Configurar sistema")
@app_commands.describe(canal="Canal de verificação", cargo="Cargo verificado")
async def configurar(interaction: discord.Interaction, canal: discord.TextChannel, cargo: discord.Role):
    if not interaction.user.guild_permissions.manage_guild:
        return await interaction.response.send_message("❌ Sem permissão.", ephemeral=True)

    config["canal_verificacao"] = canal.id
    config["cargo_verificado"] = cargo.id
    save_config()

    embed = discord.Embed(
        title="⚙️ Sistema Configurado",
        description="Tudo pronto para uso!",
        color=discord.Color.blurple(),
    )
    embed.add_field(name="Canal", value=canal.mention, inline=False)
    embed.add_field(name="Cargo", value=cargo.mention, inline=False)
    embed.set_footer(text="No Render grátis, alterações podem ser perdidas após reinícios/spin down.")

    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="setup", description="Enviar painel")
async def setup(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.manage_guild:
        return await interaction.response.send_message("❌ Sem permissão.", ephemeral=True)

    if not config.get("canal_verificacao") or not config.get("cargo_verificado"):
        return await interaction.response.send_message(
            "⚠️ Configure primeiro com `/configurar`.",
            ephemeral=True,
        )

    embed = discord.Embed(
        title="🔐 Verificação",
        description="Clique no botão abaixo para iniciar sua verificação.",
        color=discord.Color.blurple(),
    )
    embed.set_footer(text="Sistema automático")

    await interaction.response.send_message("Painel enviado!", ephemeral=True)
    await interaction.channel.send(embed=embed, view=Painel())


@bot.event
async def on_ready():
    bot.add_view(Painel())
    try:
        synced = await bot.tree.sync()
        logger.info("Slash commands sincronizados: %s", len(synced))
    except Exception as exc:
        logger.warning("Falha ao sincronizar slash commands: %s", exc)

    logger.info("✅ Bot online como %s", bot.user)


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("A variável de ambiente TOKEN não foi definida.")

    threading.Thread(target=start_healthcheck_server, daemon=True).start()
    bot.run(TOKEN)
