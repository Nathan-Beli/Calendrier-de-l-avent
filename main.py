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


class ClaimRewardButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"claim_reward:(?P<role_ids>[0-9]+(?:,[0-9]+){0,3})"
):
    """Bouton persistant : jusqu'à quatre rôles sont stockés dans son custom_id."""

    def __init__(self, role_ids: list[int]):
        self.role_ids = role_ids
        ids_text = ",".join(str(role_id) for role_id in role_ids)
        super().__init__(
            discord.ui.Button(
                label="🎁 Récupérer ma récompense",
                style=discord.ButtonStyle.success,
                custom_id=f"claim_reward:{ids_text}"
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        role_ids = [int(value) for value in match["role_ids"].split(",")]
        return cls(role_ids)

    async def callback(self, interaction: discord.Interaction):
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "❌ Cette récompense peut seulement être récupérée dans le serveur.",
                ephemeral=True
            )
            return

        member = interaction.user
        roles = [interaction.guild.get_role(role_id) for role_id in self.role_ids]

        if any(role is None for role in roles):
            await interaction.response.send_message(
                "❌ Un des rôles associés à cette récompense n'existe plus.",
                ephemeral=True
            )
            return

        roles = [role for role in roles if role is not None]
        missing_roles = [role for role in roles if role not in member.roles]

        if not missing_roles:
            await interaction.response.send_message(
                "Tu as déjà récupéré tous les rôles de cette récompense ! 🎉",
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

        if any(role >= me.top_role for role in missing_roles):
            await interaction.response.send_message(
                "❌ Je ne peux pas attribuer un des rôles : place mon rôle au-dessus de tous les rôles de récompense dans la hiérarchie Discord.",
                ephemeral=True
            )
            return

        try:
            await member.add_roles(
                *missing_roles,
                reason="Récompense récupérée avec le calendrier de l'avent"
            )
            role_names = ", ".join(f"**{role.name}**" for role in missing_roles)
            await interaction.response.send_message(
                f"🎉 Félicitations ! Tu as récupéré ta récompense : {role_names}.",
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Discord m'empêche d'ajouter ces rôles. Vérifie ma permission **Gérer les rôles** et ma position dans la hiérarchie.",
                ephemeral=True
            )
        except discord.HTTPException:
            await interaction.response.send_message(
                "❌ Une erreur Discord est survenue. Réessaie dans quelques instants.",
                ephemeral=True
            )


# Les boutons déjà publiés continuent de fonctionner après un redémarrage.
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
    role="Premier rôle attribué quand un membre récupère la récompense",
    image="Téléverse l'image de la récompense",
    role_2="Deuxième rôle (facultatif)",
    role_3="Troisième rôle (facultatif)",
    role_4="Quatrième rôle (facultatif)"
)
async def calendrier(
    interaction: discord.Interaction,
    recompense: str,
    role: discord.Role,
    image: discord.Attachment,
    role_2: discord.Role = None,
    role_3: discord.Role = None,
    role_4: discord.Role = None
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

    selected_roles = [selected for selected in (role, role_2, role_3, role_4) if selected is not None]
    # Retire les doublons si le même rôle a été choisi plusieurs fois.
    selected_roles = list({selected.id: selected for selected in selected_roles}.values())

    embed = discord.Embed(
        title="🎁 Calendrier de l'avent",
        description=recompense,
        color=discord.Color.from_rgb(40, 120, 85),
        timestamp=datetime.now(timezone.utc)
    )
    embed.set_image(url=image.url)
    embed.set_footer(text=f"Publié par {interaction.user.display_name}")

    view = discord.ui.View(timeout=None)
    view.add_item(ClaimRewardButton([selected.id for selected in selected_roles]))

    try:
        role_mentions = " ".join(selected.mention for selected in selected_roles)
        await channel.send(
            content=f"🎄 **Nouvelle récompense !** {role_mentions}",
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
