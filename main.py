import os
import threading
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands
from flask import Flask, jsonify

TOKEN = os.getenv("TOKEN")
CHANNEL_ID = 1576027663728902384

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


class ClaimRewardButton(discord.ui.DynamicItem[discord.ui.Button], template=r"claim_reward:(?P<role_id>[0-9]+)"):
    """Bouton persistant : le rôle à attribuer est enregistré dans son custom_id."""

    def __init__(self, role_id: int):
        self.role_id = role_id
        super().__init__(
            discord.ui.Button(
                label="🎁 Récupérer ma récompense",
                style=discord.ButtonStyle.success,
                custom_id=f"claim_reward:{role_id}"
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["role_id"]))

    async def callback(self, interaction: discord.Interaction):
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "❌ Cette récompense peut seulement être récupérée dans le serveur.",
                ephemeral=True
            )
            return

        role = interaction.guild.get_role(self.role_id)
        if role is None:
            await interaction.response.send_message(
                "❌ Le rôle associé à cette récompense n'existe plus.",
                ephemeral=True
            )
            return

        member = interaction.user
        if role in member.roles:
            await interaction.response.send_message(
                "Tu as déjà récupéré cette récompense ! 🎉",
                ephemeral=True
            )
            return

        me = interaction.guild.me
        if me is None or not me.guild_permissions.manage_roles:
            await interaction.response.send_message(
                "❌ Le bot n'a pas la permission **Gérer les rôles**.",
                ephemeral=True
            )
            return

        if role >= me.top_role:
            await interaction.response.send_message(
                "❌ Je ne peux pas attribuer ce rôle : place mon rôle au-dessus du rôle de récompense dans la hiérarchie Discord.",
                ephemeral=True
            )
            return

        try:
            await member.add_roles(role, reason="Récompense récupérée avec le calendrier de l'avent")
            await interaction.response.send_message(
                f"🎉 Félicitations ! Tu as récupéré ta récompense : **{role.name}**.",
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Discord m'empêche d'ajouter ce rôle. Vérifie ma permission **Gérer les rôles** et ma position dans la hiérarchie.",
                ephemeral=True
            )
        except discord.HTTPException:
            await interaction.response.send_message(
                "❌ Une erreur Discord est survenue. Réessaie dans quelques instants.",
                ephemeral=True
            )


# Permet aux boutons déjà publiés de continuer à fonctionner après un redémarrage.
bot.add_dynamic_items(ClaimRewardButton)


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
    role="Rôle attribué automatiquement quand un membre récupère la récompense",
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
    embed.set_image(url=image.url)
    embed.set_footer(text=f"Publié par {interaction.user.display_name}")

    view = discord.ui.View(timeout=None)
    view.add_item(ClaimRewardButton(role.id))

    try:
        await channel.send(
            content=f"🎄 **Nouvelle récompense !** {role.mention}",
            embed=embed,
            view=view,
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


if TOKEN:
    threading.Thread(target=start_discord_bot, daemon=True, name="discord-bot").start()
else:
    print("ERREUR : ajoute TOKEN dans les variables d'environnement de Canner.")
