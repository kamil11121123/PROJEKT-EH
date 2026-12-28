
import asyncio
import json
import os
import random
import sys
from datetime import datetime
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

TOKEN = "MTU4NzE1NDI2Njg5MDU3MTkyMQ.GQ9aCF.NdLydcCe4oGk2RUy5jGvIpUsbw_pin9UaF2KWk"

PLIK_BAZY = "baza_eh.json"

EMOTKA_AKTYWNY = "🟢"
EMOTKA_NIEAKTYWNY = "🔴"
EMOTKA_KROPKA = "🟣"

SLOWA_ADMIN = [
    "owner", "co-owner", "zastępca", "zastepca", "zarząd", "zarzad",
    "head", "staff", "technik", "dev", "opiekun", "opk",
    "admin", "administrator", "adm", "mod", "moderator",
    "helper", "support", "sup", "trial", "kierownik", "dyrektor",
    "właściciel", "wlasciciel", "prowadzący", "prowadzacy"
]

SLOWA_WYKLUCZONE = [
    "cywil", "obywatel", "blacklista", "blacklist", "ban", "mute",
    "zweryfikowany", "niezweryfikowany", "gracz", "member", "user", "bot"
]

OBSADA_LOCK = asyncio.Lock()


def wczytaj_baze() -> dict:
    domyslna = {
        "zweryfikowani": {},
        "role_weryfikacji": {},
        "przedzialki_role": [],
        "obsada_role": [],
        "obsada_wykluczone": [],
        "obsada_kanal": None,
        "obsada_wiadomosci": [],
    }
    if not os.path.exists(PLIK_BAZY):
        return domyslna
    try:
        with open(PLIK_BAZY, "r", encoding="utf-8") as f:
            dane = json.load(f)
        if not isinstance(dane, dict):
            raise ValueError("Baza nie jest obiektem JSON")
        for k, v in domyslna.items():
            if k not in dane:
                dane[k] = v
        return dane
    except Exception as e:
        backup_nazwa = f"{PLIK_BAZY}.bak"
        try:
            os.replace(PLIK_BAZY, backup_nazwa)
            print(f"[BAZA] Uszkodzony plik przeniesiono do {backup_nazwa}: {e}")
        except Exception:
            print(f"[BAZA] Błąd odczytu bazy: {e}")
        return domyslna


def zapisz_baze(dane: dict) -> None:
    tmp_plik = f"{PLIK_BAZY}.tmp"
    with open(tmp_plik, "w", encoding="utf-8") as f:
        json.dump(dane, f, ensure_ascii=False, indent=2)
    os.replace(tmp_plik, PLIK_BAZY)


baza = wczytaj_baze()


def czy_rola_administracyjna(rola: discord.Role) -> bool:
    if rola.is_default() or rola.managed:
        return False
    nazwa = rola.name.lower()
    if any(wykl in nazwa for wykl in SLOWA_WYKLUCZONE):
        return False
    return any(slowo in nazwa for slowo in SLOWA_ADMIN)


def pobierz_role_do_obsady(guild: discord.Guild) -> list[int]:
    przedzialki_ids = {int(x) for x in baza.get("przedzialki_role", []) if str(x).isdigit()}
    wykluczone_ids = {int(x) for x in baza.get("obsada_wykluczone", []) if str(x).isdigit()}
    zapisane_ids = [int(x) for x in baza.get("obsada_role", []) if str(x).isdigit()]

    if not zapisane_ids:
        wykryte = [
            r.id for r in guild.roles
            if r.id not in przedzialki_ids
            and r.id not in wykluczone_ids
            and czy_rola_administracyjna(r)
        ]
        baza["obsada_role"] = wykryte
        zapisz_baze(baza)
        return wykryte

    return [rid for rid in zapisane_ids if rid not in przedzialki_ids]


def podziel_na_wiadomosci(linie: list[str], limit: int = 1950) -> list[str]:
    czesci: list[str] = []
    aktualna = ""

    for linia in linie:
        if len(linia) > limit:
            if aktualna.strip():
                czesci.append(aktualna.strip())
                aktualna = ""
            tokeny = linia.split(" ")
            chunk = ""
            for token in tokeny:
                kandydat_token = f"{chunk} {token}".strip() if chunk else token
                if len(kandydat_token) > limit:
                    if chunk:
                        czesci.append(chunk)
                    chunk = token[:limit]
                else:
                    chunk = kandydat_token
            if chunk:
                czesci.append(chunk)
            continue

        kandydat = f"{aktualna}\n{linia}" if aktualna else linia
        if len(kandydat) > limit:
            if aktualna.strip():
                czesci.append(aktualna.strip())
            aktualna = linia
        else:
            aktualna = kandydat

    if aktualna.strip():
        czesci.append(aktualna.strip())

    return czesci or ["Brak danych do wyświetlenia."]


def generuj_czesci_obsady(guild: discord.Guild) -> list[str]:
    przedzialki_ids = [int(x) for x in baza.get("przedzialki_role", []) if str(x).isdigit()]
    obsada_ids = set(pobierz_role_do_obsady(guild))

    przedzialki = [r for r in guild.roles if r.id in przedzialki_ids and not r.is_default()]
    przedzialki.sort(key=lambda r: r.position, reverse=True)

    role_zwykle = [
        r for r in guild.roles
        if r.id in obsada_ids and not r.is_default() and r.id not in przedzialki_ids
    ]
    role_zwykle.sort(key=lambda r: r.position, reverse=True)

    linie: list[str] = ["**OBSADA ADMIN**", "", "\u200b", ""]

    if not przedzialki:
        if not role_zwykle:
            linie.append(f"{EMOTKA_KROPKA} Brak ról w obsadzie (użyj `/korekta` aby dodać role).")
            return podziel_na_wiadomosci(linie)
        for rola in role_zwykle:
            linie.append(rola.mention)
            if rola.members:
                for member in rola.members:
                    status_txt = (
                        f"{EMOTKA_AKTYWNY} (Aktywny/a)"
                        if member.status != discord.Status.offline
                        else f"{EMOTKA_NIEAKTYWNY} (Nieaktywny/a)"
                    )
                    linie.append(f"{EMOTKA_KROPKA} {member.mention} {status_txt}")
            else:
                linie.append(f"{EMOTKA_KROPKA} Brak")
            linie.append("")
        return podziel_na_wiadomosci(linie)

    for idx, przedzial in enumerate(przedzialki):
        gorna_granica = przedzial.position
        dolna_granica = przedzialki[idx + 1].position if idx + 1 < len(przedzialki) else -1

        linie.append(przedzial.mention)
        linie.extend(["", "\u200b", ""])

        role_w_sekcji = [
            r for r in role_zwykle
            if dolna_granica < r.position < gorna_granica
        ]

        if not role_w_sekcji:
            linie.append(f"{EMOTKA_KROPKA} Brak ról")
            linie.append("")
            continue

        for rola in role_w_sekcji:
            linie.append(rola.mention)
            if rola.members:
                for member in rola.members:
                    status_txt = (
                        f"{EMOTKA_AKTYWNY} (Aktywny/a)"
                        if member.status != discord.Status.offline
                        else f"{EMOTKA_NIEAKTYWNY} (Nieaktywny/a)"
                    )
                    linie.append(f"{EMOTKA_KROPKA} {member.mention} {status_txt}")
            else:
                linie.append(f"{EMOTKA_KROPKA} Brak")
            linie.append("")

    return podziel_na_wiadomosci(linie)


async def zaktualizuj_wiadomosci_obsady(bot_client: commands.Bot) -> None:
    async with OBSADA_LOCK:
        kanal_id = baza.get("obsada_kanal")
        msg_ids = list(baza.get("obsada_wiadomosci", []))
        if not kanal_id or not msg_ids:
            return

        kanal = bot_client.get_channel(int(kanal_id))
        if not isinstance(kanal, discord.TextChannel) or not kanal.guild:
            return

        czesci = generuj_czesci_obsady(kanal.guild)

        if len(czesci) != len(msg_ids):
            nowe_ids = []
            for tresc in czesci:
                msg = await kanal.send(content=tresc, allowed_mentions=discord.AllowedMentions.none())
                nowe_ids.append(msg.id)
            baza["obsada_wiadomosci"] = nowe_ids
            zapisz_baze(baza)
            for old_id in msg_ids:
                try:
                    old_msg = await kanal.fetch_message(int(old_id))
                    await old_msg.delete()
                except Exception:
                    pass
            return

        try:
            for msg_id, tresc in zip(msg_ids, czesci):
                msg = await kanal.fetch_message(int(msg_id))
                await msg.edit(content=tresc, allowed_mentions=discord.AllowedMentions.none())
        except Exception as e:
            print(f"Błąd odświeżania obsady: {e}")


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
        intents.presences = True
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        self.add_view(VerifyPanelView())
        await self.tree.sync()
        print(f"Zsynchronizowano komendy dla {self.user}")

    async def on_ready(self):
        await self.change_presence(activity=discord.Activity(type=discord.ActivityType.playing, name="Project EH"))
        if not self.odswiez_obsade.is_running():
            self.odswiez_obsade.start()
        print(f"Project EH online jako {self.user}!")

    @tasks.loop(seconds=60)
    async def odswiez_obsade(self):
        await zaktualizuj_wiadomosci_obsady(self)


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


@bot.tree.command(name="przedzialki", description="Ustawia role-przedziałki (do 10 ról) do obsady administracji")
@app_commands.describe(
    rola1="Przedziałka 1",
    rola2="Przedziałka 2",
    rola3="Przedziałka 3",
    rola4="Przedziałka 4",
    rola5="Przedziałka 5",
    rola6="Przedziałka 6",
    rola7="Przedziałka 7",
    rola8="Przedziałka 8",
    rola9="Przedziałka 9",
    rola10="Przedziałka 10",
    wyczysc="True = nadpisuje poprzednią listę przedziałek"
)
async def przedzialki_cmd(
    interaction: discord.Interaction,
    rola1: discord.Role,
    rola2: Optional[discord.Role] = None,
    rola3: Optional[discord.Role] = None,
    rola4: Optional[discord.Role] = None,
    rola5: Optional[discord.Role] = None,
    rola6: Optional[discord.Role] = None,
    rola7: Optional[discord.Role] = None,
    rola8: Optional[discord.Role] = None,
    rola9: Optional[discord.Role] = None,
    rola10: Optional[discord.Role] = None,
    wyczysc: bool = True
):
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        return
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ Tylko administrator może ustawiać przedziałki!", ephemeral=True)
        return

    wybrane = [r for r in [rola1, rola2, rola3, rola4, rola5, rola6, rola7, rola8, rola9, rola10] if r is not None]
    lista_ids = [] if wyczysc else [int(x) for x in baza.get("przedzialki_role", []) if str(x).isdigit()]

    for r in wybrane:
        if r.id not in lista_ids:
            lista_ids.append(r.id)

    baza["przedzialki_role"] = lista_ids
    zapisz_baze(baza)

    mentions = ", ".join(f"<@&{rid}>" for rid in lista_ids)
    await interaction.response.send_message(f"✅ Zapisano przedziałki ({len(lista_ids)}): {mentions}", ephemeral=True)


@bot.tree.command(name="obsada", description="Automatycznie wykrywa role administracyjne, wysyła obsadę i odświeża ją")
@app_commands.describe(
    kanal="Kanał, na którym ma być obsada (domyślnie obecny)",
    od_nowa="True = wykrywa role administracyjne od zera (resetuje poprzednią listę)"
)
async def obsada_cmd(
    interaction: discord.Interaction,
    kanal: Optional[discord.TextChannel] = None,
    od_nowa: bool = False
):
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        return
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ Tylko administrator może ustawić obsadę!", ephemeral=True)
        return

    cel = kanal or interaction.channel
    if not isinstance(cel, discord.TextChannel):
        await interaction.response.send_message("❌ Nieprawidłowy kanał.", ephemeral=True)
        return

    async with OBSADA_LOCK:
        if od_nowa:
            baza["obsada_role"] = []
            baza["obsada_wykluczone"] = []

        czesci = generuj_czesci_obsady(interaction.guild)
        msg_ids: list[int] = []

        for tresc in czesci:
            msg = await cel.send(content=tresc, allowed_mentions=discord.AllowedMentions.none())
            msg_ids.append(msg.id)

        baza["obsada_kanal"] = cel.id
        baza["obsada_wiadomosci"] = msg_ids
        zapisz_baze(baza)

    await interaction.response.send_message(
        f"✅ Wysłano obsadę ({len(msg_ids)} wiad., wykryto {len(baza['obsada_role'])} ról) na {cel.mention}.\n"
        f"Aby dodać lub usunąć role z listy, użyj `/korekta`.",
        ephemeral=True
    )


@bot.tree.command(name="korekta", description="Dodaje lub odejmuje role (do 10 naraz) z listy obsady administracji")
@app_commands.describe(
    akcja="Wybierz: dodaj albo odejmij",
    rola1="Rola 1",
    rola2="Rola 2",
    rola3="Rola 3",
    rola4="Rola 4",
    rola5="Rola 5",
    rola6="Rola 6",
    rola7="Rola 7",
    rola8="Rola 8",
    rola9="Rola 9",
    rola10="Rola 10",
)
@app_commands.choices(akcja=[
    app_commands.Choice(name="dodaj", value="dodaj"),
    app_commands.Choice(name="odejmij", value="odejmij"),
])
async def korekta_cmd(
    interaction: discord.Interaction,
    akcja: app_commands.Choice[str],
    rola1: discord.Role,
    rola2: Optional[discord.Role] = None,
    rola3: Optional[discord.Role] = None,
    rola4: Optional[discord.Role] = None,
    rola5: Optional[discord.Role] = None,
    rola6: Optional[discord.Role] = None,
    rola7: Optional[discord.Role] = None,
    rola8: Optional[discord.Role] = None,
    rola9: Optional[discord.Role] = None,
    rola10: Optional[discord.Role] = None,
):
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        return
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ Tylko administrator może używać `/korekta`!", ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True)

    wybrane = [r for r in [rola1, rola2, rola3, rola4, rola5, rola6, rola7, rola8, rola9, rola10] if r is not None]
    aktualne_ids = pobierz_role_do_obsady(interaction.guild)
    wykluczone_ids = [int(x) for x in baza.get("obsada_wykluczone", []) if str(x).isdigit()]

    if akcja.value == "dodaj":
        dodane = []
        juz_sa = []
        for r in wybrane:
            if r.id in wykluczone_ids:
                wykluczone_ids.remove(r.id)
            if r.id not in aktualne_ids:
                aktualne_ids.append(r.id)
                dodane.append(r.mention)
            else:
                juz_sa.append(r.mention)

        baza["obsada_role"] = aktualne_ids
        baza["obsada_wykluczone"] = wykluczone_ids
        zapisz_baze(baza)
        await zaktualizuj_wiadomosci_obsady(bot)

        opis = []
        if dodane:
            opis.append(f"✅ Dodano do obsady: {', '.join(dodane)}")
        if juz_sa:
            opis.append(f"ℹ️ Te role już były na liście: {', '.join(juz_sa)}")
        await interaction.followup.send("\n".join(opis), ephemeral=True)

    else:
        usuniete = []
        brak_na_liscie = []
        for r in wybrane:
            if r.id in aktualne_ids:
                aktualne_ids.remove(r.id)
                if r.id not in wykluczone_ids:
                    wykluczone_ids.append(r.id)
                usuniete.append(r.mention)
            else:
                brak_na_liscie.append(r.mention)

        baza["obsada_role"] = aktualne_ids
        baza["obsada_wykluczone"] = wykluczone_ids
        zapisz_baze(baza)
        await zaktualizuj_wiadomosci_obsady(bot)

        opis = []
        if usuniete:
            opis.append(f"✅ Usunięto z obsady: {', '.join(usuniete)}")
        if brak_na_liscie:
            opis.append(f"❌ Danej roli nie ma wpisanej w obsadę: {', '.join(brak_na_liscie)}")
        await interaction.followup.send("\n".join(opis), ephemeral=True)


if __name__ == "__main__":
    if not TOKEN or TOKEN == "Wklej_tutaj_swój_token_między_cudzysłowy":
        print("[BŁĄD] Wklej swój TOKEN bota w zmiennej TOKEN przed uruchomieniem.")
        sys.exit(1)
    try:
        bot.run(TOKEN)
    except discord.PrivilegedIntentsRequired:
        print("[BŁĄD] Włącz Presence Intent, Server Members Intent i Message Content Intent w Discord Developer Portal.")
        sys.exit(1)
