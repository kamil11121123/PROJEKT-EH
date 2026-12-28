TOKEN = "MTU4NzE1NDI2Njg5MDU3MTkyMQ.GdGPpF.sSuk5dK9sh2cmKnE5W1RKwNj6mbkO4Z4XTBTyY"

import json
import os
import random
from datetime import datetime
from typing import Optional
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

PLIK_BAZY = "baza_eh.json"


def wczytaj_baze() -> dict:
    domyslna = {
        "zweryfikowani": {},
        "role_weryfikacji": {}
    }
    if not os.path.exists(PLIK_BAZY):
        return domyslna
    try:
        with open(PLIK_BAZY, "r", encoding="utf-8") as f:
            dane = json.load(f)
        for k, v in domyslna.items():
            if k not in dane:
                dane[k] = v
        return dane
    except Exception:
        return domyslna


def zapisz_baze(dane: dict) -> None:
    with open(PLIK_BAZY, "w", encoding="utf-8") as f:
        json.dump(dane, f, ensure_ascii=False, indent=2)


baza = wczytaj_baze()


def pobierz_role_weryfikacji(guild: Optional[discord.Guild], channel_id: Optional[int] = None) -> Optional[discord.Role]:
    if not guild:
        return None
    role_map = baza.get("role_weryfikacji", {})
    rola_id = None
    if channel_id and f"channel:{channel_id}" in role_map:
        rola_id = role_map[f"channel:{channel_id}"]
    elif f"guild:{guild.id}" in role_map:
        rola_id = role_map[f"guild:{guild.id}"]
    return guild.get_role(int(rola_id)) if rola_id else None


class VerifyCodeModal(discord.ui.Modal, title="Project EH — Weryfikacja"):
    nick_roblox = discord.ui.TextInput(
        label="Twój dokładny nick z Roblox",
        placeholder="Np. JanKowalski",
        max_length=50,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=True)
        nick = self.nick_roblox.value.strip()
        kod = f"EH-{random.randint(1000, 9999)}"

        embed = discord.Embed(
            title="🔗 Weryfikacja Roblox — Project EH",
            description=(
                f"Aby zweryfikować konto **{nick}**:\n\n"
                f"1️⃣ Skopiuj kod:\n```{kod}```\n"
                f"2️⃣ Wklej go do **Bio / About** na swoim profilu Roblox.\n"
                f"3️⃣ Zapisz profil i kliknij **Sprawdź weryfikację**."
            ),
            color=discord.Color.blue(),
            timestamp=datetime.now()
        )
        view = VerifyCheckActionView(interaction.user.id, nick, kod, interaction.channel_id)
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)


class VerifyCheckActionView(discord.ui.View):
    def __init__(self, discord_id: int, roblox_nick: str, kod: str, channel_id: Optional[int] = None):
        super().__init__(timeout=600)
        self.discord_id = discord_id
        self.roblox_nick = roblox_nick
        self.kod = kod
        self.channel_id = channel_id

    @discord.ui.button(label="✅ Sprawdź weryfikację", style=discord.ButtonStyle.green)
    async def check_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.discord_id:
            await interaction.response.send_message("❌ To nie Twój panel!", ephemeral=True)
            return

        await interaction.response.defer(thinking=True, ephemeral=True)

        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                async with session.post(
                    "https://users.roblox.com/v1/usernames/users",
                    json={"usernames": [self.roblox_nick], "excludeBannedUsers": False}
                ) as resp:
                    data = await resp.json()
                    if not data.get("data"):
                        await interaction.followup.send(f"❌ Nie znaleziono konta `{self.roblox_nick}` na Robloxie!", ephemeral=True)
                        return
                    user_id = data["data"][0]["id"]

                async with session.get(f"https://users.roblox.com/v1/users/{user_id}") as resp:
                    user_data = await resp.json()
                    opis = user_data.get("description", "") or ""
        except Exception:
            await interaction.followup.send("❌ Błąd połączenia z Roblox API. Spróbuj ponownie.", ephemeral=True)
            return

        if self.kod in opis:
            baza["zweryfikowani"][str(self.discord_id)] = self.roblox_nick
            zapisz_baze(baza)

            info_roli = ""
            if interaction.guild and isinstance(interaction.user, discord.Member):
                rola = pobierz_role_weryfikacji(interaction.guild, self.channel_id or interaction.channel_id)
                if rola:
                    try:
                        await interaction.user.add_roles(rola, reason="Weryfikacja Roblox - Project EH")
                        info_roli = f"\nNadano rolę: {rola.mention}"
                    except discord.Forbidden:
                        info_roli = f"\n⚠️ Przesuń rolę bota wyżej niż {rola.mention}!"
                else:
                    info_roli = "\n⚠️ Nie ustawiono roli weryfikacji w `/weryfikacja`."

            await interaction.followup.send(
                f"✅ Zweryfikowano pomyślnie jako **{self.roblox_nick}**!{info_roli}",
                ephemeral=True
            )
        else:
            await interaction.followup.send(
                f"❌ Nie znaleziono kodu `{self.kod}` w Bio profilu `{self.roblox_nick}`.",
                ephemeral=True
            )


class VerifyPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Zweryfikuj się", style=discord.ButtonStyle.green, custom_id="eh_verify_btn")
    async def zweryfikuj_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(VerifyCodeModal())


class ProjectEHBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        self.add_view(VerifyPanelView())
        await self.tree.sync()
        print(f"Zsynchronizowano komendy dla {self.user}")

    async def on_ready(self):
        await self.change_presence(activity=discord.Activity(type=discord.ActivityType.playing, name="Project EH"))
        print(f"Project EH online jako {self.user}!")


bot = ProjectEHBot()


@bot.tree.command(name="weryfikacja", description="Wysyła panel weryfikacji i ustawia rolę nadawaną po weryfikacji")
@app_commands.describe(rola="Rola nadawana po pomyślnej weryfikacji (np. @Zweryfikowany)")
async def weryfikacja_cmd(interaction: discord.Interaction, rola: discord.Role):
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        return
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ Tylko administrator może ustawić panel weryfikacji!", ephemeral=True)
        return

    baza["role_weryfikacji"][f"guild:{interaction.guild.id}"] = rola.id
    if interaction.channel_id:
        baza["role_weryfikacji"][f"channel:{interaction.channel_id}"] = rola.id
    zapisz_baze(baza)

    embed = discord.Embed(
        title="✅ WERYFIKACJA — PROJECT EH",
        description=(
            "Kliknij zielony przycisk poniżej, aby powiązać swoje konto **Roblox** z Discordem.\n"
            f"Nadawana rola: {rola.mention}"
        ),
        color=discord.Color.green(),
        timestamp=datetime.now()
    )
    await interaction.response.send_message(embed=embed, view=VerifyPanelView())


if __name__ == "__main__":
    bot.run(TOKEN)
