import os
import threading
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands
from flask import Flask, jsonify

TOKEN = os.getenv("TOKEN")
CHANNEL_ID = 1576027663728902384

# Canner démarre l'application avec Gunicorn via main:app.
app = Flask(__name__)


@app.get("/")
def home():
    return """
    <!doctype html>
    <html lang="fr">
      <head><meta charset="utf-8"><title>Calendrier Bot</title></head>
      <body style="font-family:Arial;background:#111827;color:white;text-align:center;padding:60px">
        <h1>🎄 Calendrier Bot</h1>
        <p>Le site fonctionne.</p>
        <p>Consulte /health pour vérifier le bot Discord.</p>
      </body>
    </html>
    """


intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


@app.get("/health")
def health():
    return jsonify({
        "service": "online",
        "discord_bot": "online" if bot.is_ready() else "starting_or_offline"
    })


@bot.event
async def on_ready():
    try:
        synced = await bot.tree.sync()
        print(f"Connecté en tant que {bot.user} | {len(synced)} commande(s) synchronisée(s)")
    except Exception as error:
        print(f"Erreur de synchronisation des commandes : {error}")


@bot.tree.command(name="calendrier", description="Publier une récompense du calendrier")
@app_commands.describe(
    recompense="Décris la récompense à gagner",
    role="Rôle associé à la récompense",
    image="Téléverse l'image de la récompense"
)
async def calendrier(
    interaction: discord.Interaction,
    recompense: str,
    role: discord.Role,
    image: discord.Attachment
):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message(
            "❌ Tu dois être administrateur pour utiliser cette commande.",
            ephemeral=True
        )
        return

    if not image.content_type or not image.content_type.startswith("image/"):
        await interaction.response.send_message(
            "❌ Le fichier doit être une image (PNG, JPG, GIF, WEBP, etc.).",
            ephemeral=True
        )
        return

    channel = interaction.guild.get_channel(CHANNEL_ID) if interaction.guild else None
    if channel is None or not isinstance(channel, discord.TextChannel):
        await interaction.response.send_message(
            "❌ Je ne trouve pas le salon configuré. Vérifie l'ID du salon.",
            ephemeral=True
        )
        return

    embed = discord.Embed(
        title="🎁 Calendrier de l'avent",
        description=recompense,
        color=discord.Color.from_rgb(40, 120, 85),
        timestamp=datetime.now(timezone.utc)
    )
    embed.add_field(name="🎭 Rôle à ajouter", value=role.mention, inline=False)
    embed.set_image(url=image.url)
    embed.set_footer(text=f"Publié par {interaction.user.display_name}")

    try:
        await channel.send(
            content=f"🎄 **Nouvelle récompense !** {role.mention}",
            embed=embed,
            allowed_mentions=discord.AllowedMentions(roles=True)
        )
        await interaction.response.send_message(
            f"✅ La récompense a été publiée dans {channel.mention} !",
            ephemeral=True
        )
    except discord.Forbidden:
        await interaction.response.send_message(
            "❌ Je n'ai pas la permission d'envoyer des messages ou des embeds dans ce salon.",
            ephemeral=True
        )
    except discord.HTTPException as error:
        await interaction.response.send_message(
            f"❌ Discord n'a pas pu publier le message : {error}",
            ephemeral=True
        )


def start_discord_bot():
    if not TOKEN:
        print("ERREUR : la variable d'environnement TOKEN est absente.")
        return
    bot.run(TOKEN)


# Le bot doit aussi démarrer lorsque Canner charge main:app avec Gunicorn.
if TOKEN:
    threading.Thread(target=start_discord_bot, daemon=True, name="discord-bot").start()
else:
    print("ERREUR : ajoute TOKEN dans les variables d'environnement de Canner.")
