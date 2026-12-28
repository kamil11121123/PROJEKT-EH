TOKEN = "MTU4NzE1NDI2Njg5MDU3MTkyMQ.GcHPZX.yLSyDWwXO6R3xR_7mIPeHeCssXpLR_xRsRjcHs"

import json
import os
import random
from datetime import datetime, timedelta
from typing import Optional
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

PLIK_BAZY = "baza_szczecin.json"
NAZWA_ROLI_DEV = "bot.dev"
NAZWA_ROLI_OBYWATEL = "Obywatel"
BANER_SZCZECIN = "https://images.unsplash.com/photo-1513635269975-59663e0ac1ad?auto=format&fit=crop&w=1200&q=80"


def wczytaj_baze() -> dict:
    domyslna = {
        "baza_dowodow": {},
        "baza_pojazdow": {},
        "uprawnienia_rol": {},
        "zweryfikowani": {},
        "kanaly_bazy_policji": {},
        "role_weryfikacji": {},
        "licznik_wydan": 1,
        "kanal_powitan": None,
        "kanal_odlotow": None
    }
    if not os.path.exists(PLIK_BAZY):
        return domyslna
    try:
        with open(PLIK_BAZY, "r", encoding="utf-8") as f:
            dane = json.load(f)
        if not isinstance(dane, dict):
            return domyslna
        for k, v in domyslna.items():
            if k not in dane or (dane[k] is None and v is not None):
                dane[k] = v
        return dane
    except Exception as e:
        print(f"Błąd odczytu bazy: {e}")
        return domyslna


def zapisz_baze(dane: dict) -> None:
    try:
        with open(PLIK_BAZY, "w", encoding="utf-8") as f:
            json.dump(dane, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Błąd zapisu bazy: {e}")


baza = wczytaj_baze()
baza_dowodow: dict = baza["baza_dowodow"]
baza_pojazdow: dict = baza["baza_pojazdow"]
uprawnienia_rol: dict = baza["uprawnienia_rol"]
zweryfikowani: dict = baza["zweryfikowani"]
kanaly_bazy_policji: dict = baza["kanaly_bazy_policji"]
role_weryfikacji: dict = baza["role_weryfikacji"]


def zapisz_wszystko() -> None:
    baza["baza_dowodow"] = baza_dowodow
    baza["baza_pojazdow"] = baza_pojazdow
    baza["uprawnienia_rol"] = uprawnienia_rol
    baza["zweryfikowani"] = zweryfikowani
    baza["kanaly_bazy_policji"] = kanaly_bazy_policji
    baza["role_weryfikacji"] = role_weryfikacji
    zapisz_baze(baza)


def pobierz_role_weryfikacji(guild: Optional[discord.Guild], channel_id: Optional[int] = None) -> Optional[discord.Role]:
    if not guild:
        return None
    rola_id = None
    if channel_id and f"channel:{channel_id}" in role_weryfikacji:
        rola_id = role_weryfikacji[f"channel:{channel_id}"]
    elif f"guild:{guild.id}" in role_weryfikacji:
        rola_id = role_weryfikacji[f"guild:{guild.id}"]

    if rola_id:
        rola = guild.get_role(int(rola_id))
        if rola:
            return rola

    return discord.utils.find(
        lambda r: r.name.lower().lstrip("@") == NAZWA_ROLI_OBYWATEL.lower().lstrip("@"),
        guild.roles
    )


def pobierz_kanal_bazy_policji(interaction: discord.Interaction) -> Optional[discord.TextChannel]:
    if not interaction.guild:
        return None
    kanal_id = None
    if interaction.channel_id and f"panel:{interaction.channel_id}" in kanaly_bazy_policji:
        kanal_id = kanaly_bazy_policji[f"panel:{interaction.channel_id}"]
    elif f"guild:{interaction.guild.id}" in kanaly_bazy_policji:
        kanal_id = kanaly_bazy_policji[f"guild:{interaction.guild.id}"]
    if not kanal_id:
        return None
    kanal = interaction.guild.get_channel(int(kanal_id))
    return kanal if isinstance(kanal, discord.TextChannel) else None


def czy_ma_role_dev(user: discord.abc.User) -> bool:
    if not isinstance(user, discord.Member):
        return False
    cel = NAZWA_ROLI_DEV.lower().lstrip("@")
    return any(r.name.lower().lstrip("@") == cel for r in user.roles)


def sprawdz_uprawnienie_roli(interaction: discord.Interaction, nazwa_komendy: str) -> bool:
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        return False
    if czy_ma_role_dev(interaction.user):
        return True
    wymagane_role = uprawnienia_rol.get(nazwa_komendy, [])
    if not wymagane_role:
        return False
    user_role_ids = {r.id for r in interaction.user.roles}
    return any(int(r_id) in user_role_ids for r_id in wymagane_role)


def sprawdz_obywatela_po_nicku(
    guild: Optional[discord.Guild],
    wpisany_nick: str
) -> tuple[str, Optional[str], Optional[dict]]:
    szukany = wpisany_nick.strip().lstrip("@").lower()
    if not szukany:
        return "nie_znaleziono", None, None

    for uid, profil in baza_dowodow.items():
        if not isinstance(profil, dict):
            continue
        r_nick = str(profil.get("roblox_nick", "")).strip().lstrip("@").lower()
        if r_nick and r_nick == szukany:
            if profil.get("nr_dowodu"):
                return "ok", str(uid), profil
            return "brak_dowodu", str(uid), None

    for uid, profil in baza_dowodow.items():
        if not isinstance(profil, dict):
            continue
        d_name = str(profil.get("discord_name", "")).strip().lstrip("@").lower()
        imie_nazw = str(profil.get("imie_nazwisko", "")).strip().lower()
        if (d_name and d_name == szukany) or (imie_nazw and imie_nazw == szukany):
            if profil.get("nr_dowodu"):
                return "ok", str(uid), profil
            return "brak_dowodu", str(uid), None

    for uid, r_nick in zweryfikowani.items():
        if isinstance(r_nick, str) and r_nick.strip().lstrip("@").lower() == szukany:
            uid_str = str(uid)
            profil = baza_dowodow.get(uid_str)
            if isinstance(profil, dict) and profil.get("nr_dowodu"):
                return "ok", uid_str, profil
            return "brak_dowodu", uid_str, None

    if guild:
        for member in guild.members:
            if member.name.lower() == szukany or member.display_name.lower() == szukany:
                uid_str = str(member.id)
                profil = baza_dowodow.get(uid_str)
                if isinstance(profil, dict) and profil.get("nr_dowodu"):
                    return "ok", uid_str, profil
                return "brak_dowodu", uid_str, None

    return "nie_znaleziono", None, None


def generuj_pasek_punktow(punkty: int) -> str:
    punkty = max(0, min(24, int(punkty)))
    zapelnione = round((punkty / 24) * 10)
    puste = 10 - zapelnione
    if punkty >= 24:
        return "🟥" * 10 + f" **({punkty} / 24 pkt)**"
    elif punkty > 0:
        return ("🟨" * zapelnione) + ("🟩" * puste) + f" **({punkty} / 24 pkt)**"
    return "🟩" * 10 + " **(0 / 24 pkt)**"


def buduj_embed_dowodu(profil: dict, member: Optional[discord.abc.User] = None) -> discord.Embed:
    punkty = int(profil.get("punkty_karne", 0))
    status_prawka = "❌ ZAWIESZONE UPRAWNIENIA (24/24 pkt)" if punkty >= 24 else "✅ AKTYWNE UPRAWNIENIA"
    kategorie = str(profil.get("kategorie_prawka", "") or "").strip()
    kategorie_txt = f"✅ {kategorie}" if kategorie else "❌ Brak kategorii"
    bron = bool(profil.get("pozwolenie_bron", False))
    bron_txt = "✅ Posiada licencję na broń" if bron else "❌ Brak licencji"

    embed = discord.Embed(
        title="🇵🇱 RZECZPOSPOLITA POLSKA • DOWÓD OSOBISTY",
        description="*Oficjalny dokument tożsamości obywatela miasta Szczecin RP.*",
        color=discord.Color.from_rgb(220, 20, 60),
        timestamp=datetime.now()
    )
    if member:
        embed.set_thumbnail(url=member.display_avatar.url)

    embed.add_field(name="👤 Imię i Nazwisko", value=f"**{profil.get('imie_nazwisko', 'Brak')}**", inline=True)
    embed.add_field(name="🎂 Data urodzenia", value=f"`{profil.get('data_urodzenia', 'Brak')}`", inline=True)
    embed.add_field(name="⚧ Płeć", value=f"{profil.get('plec', 'Brak')}", inline=True)

    embed.add_field(name="🕹️ Profil Roblox", value=f"**{profil.get('roblox_nick', 'Brak')}**", inline=True)
    embed.add_field(name="🌍 Obywatelstwo", value=f"{profil.get('obywatelstwo', 'Polskie')} 🇵🇱", inline=True)
    embed.add_field(name="🆔 Seria i numer", value=f"`{profil.get('nr_dowodu', 'PL-RP-000000')}`", inline=True)

    embed.add_field(
        name="🪪 Prawo jazdy i Punkty Karne",
        value=f"**{status_prawka}**\n{generuj_pasek_punktow(punkty)}",
        inline=False
    )
    embed.add_field(name="🚗 Kategorie prawa jazdy", value=kategorie_txt, inline=False)
    embed.add_field(name="🔫 Pozwolenie na broń", value=bron_txt, inline=False)

    wydanie = profil.get("wydanie", 1)
    discord_tag = profil.get("discord_name", "Obywatel")
    embed.set_footer(text=f"Urząd Miasta Szczecin RP • Wydanie #{wydanie} • Discord: {discord_tag}")
    return embed


async def wyslij_do_bazy_lub_odpowiedz(
    interaction: discord.Interaction,
    embed: discord.Embed,
    content: Optional[str] = None,
    komunikat_sukcesu: str = "✅ Wysłano do bazy danych.",
    fallback_ephemeral: bool = False
) -> None:
    kanal_bazy = pobierz_kanal_bazy_policji(interaction)
    if kanal_bazy:
        try:
            await kanal_bazy.send(content=content, embed=embed)
            await interaction.followup.send(
                f"{komunikat_sukcesu} ({kanal_bazy.mention})",
                ephemeral=True
            )
            return
        except discord.Forbidden:
            await interaction.followup.send(
                f"❌ Bot nie ma uprawnień do wysyłania wiadomości na kanale {kanal_bazy.mention}! Sprawdź uprawnienia kanału.",
                ephemeral=True
            )
            return
        except Exception as e:
            await interaction.followup.send(
                f"❌ Błąd wysyłania na kanał {kanal_bazy.mention}: {e}",
                ephemeral=True
            )
            return

    await interaction.followup.send(content=content, embed=embed, ephemeral=fallback_ephemeral)


class ProjektSzczecinBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        self.tree.on_error = self.on_app_command_error
        self.add_view(VerifyPanelView())
        self.add_view(DowodPanelView())
        self.add_view(PolicjaPanelView())
        self.add_view(RejestracjaPanelView())
        self.add_view(TicketPanelView())
        self.add_view(TicketManageView())
        await self.tree.sync()
        print(f"Zsynchronizowano komendy dla bota: {self.user}")

    async def on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError
    ):
        print(f"Błąd komendy /{interaction.command.name if interaction.command else 'unknown'}: {error}")
        try:
            if interaction.response.is_done():
                await interaction.followup.send(f"❌ Wystąpił błąd: `{error}`", ephemeral=True)
            else:
                await interaction.response.send_message(f"❌ Wystąpił błąd: `{error}`", ephemeral=True)
        except Exception:
            pass

    async def on_ready(self):
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.playing,
                name="Projekt Szczecin RP"
            )
        )
        print(f"Projekt Szczecin gotowy jako {self.user}!")

    async def on_member_join(self, member: discord.Member):
        kanal_id = baza.get("kanal_powitan")
        if not kanal_id:
            return
        kanal = member.guild.get_channel(int(kanal_id))
        if not isinstance(kanal, discord.TextChannel):
            return

        embed = discord.Embed(
            title="🎉 Witamy na Serwerze Projekt Szczecin RP",
            description=(
                f"Cześć {member.mention}! Miło nam powitać Cię w naszym mieście.\n\n"
                f"Mamy nadzieję, że rozgrywka RP oraz atmosfera na serwerze przypadną Ci do gustu.\n"
                f"Pamiętaj o zapoznaniu się z regulaminem oraz przejściu weryfikacji!"
            ),
            color=discord.Color.from_rgb(46, 204, 113),
            timestamp=datetime.now()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_image(url=BANER_SZCZECIN)
        embed.add_field(name="👤 Gracz", value=f"`{member.name}`", inline=True)
        embed.add_field(name="🔢 Łącznie osób", value=f"`{member.guild.member_count}`", inline=True)
        embed.set_footer(text="Projekt Szczecin RP — Powitania")

        try:
            await kanal.send(content=member.mention, embed=embed)
        except Exception:
            pass

    async def on_member_remove(self, member: discord.Member):
        kanal_id = baza.get("kanal_odlotow")
        if not kanal_id:
            return
        kanal = member.guild.get_channel(int(kanal_id))
        if not isinstance(kanal, discord.TextChannel):
            return

        embed = discord.Embed(
            title="🛫 Do Widzenia — Projekt Szczecin RP",
            description=(
                f"Gracz **{member.display_name}** opuścił nasz serwer.\n\n"
                f"Mamy nadzieję, że jeszcze wrócisz na ulice Szczecina i spędzisz z nami więcej czasu!"
            ),
            color=discord.Color.from_rgb(231, 76, 60),
            timestamp=datetime.now()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_image(url=BANER_SZCZECIN)
        embed.add_field(name="👤 Nick", value=f"`{member.name}`", inline=True)
        embed.add_field(name="🔢 Pozostało osób", value=f"`{member.guild.member_count}`", inline=True)
        embed.set_footer(text="Projekt Szczecin RP — Odloty")

        try:
            await kanal.send(embed=embed)
        except Exception:
            pass


bot = ProjektSzczecinBot()


# ==========================================
# 1. WERYFIKACJA ROBLOX + WYBIERANA ROLA
# ==========================================
class VerifyCodeModal(discord.ui.Modal, title="Zweryfikuj Się — Projekt Szczecin"):
    nick_roblox = discord.ui.TextInput(
        label="Twój dokładny nick z Roblox",
        placeholder="Np. JanKowalskiRP",
        max_length=50,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=True)
        nick = self.nick_roblox.value.strip()
        kod = f"SZCZECIN-{random.randint(1000, 9999)}"

        embed = discord.Embed(
            title="🔗 Weryfikacja Konta Roblox — Projekt Szczecin",
            description=(
                f"Aby zweryfikować konto Roblox **{nick}**, wykonaj poniższe kroki:\n\n"
                f"1️⃣ Skopiuj swój kod:\n```{kod}```\n"
                f"2️⃣ Wejdź na swój profil Roblox w sekcję **Bio / About** i wklej tam ten kod.\n"
                f"3️⃣ Zapisz profil na Robloxie i kliknij przycisk **Sprawdź weryfikację** poniżej."
            ),
            color=discord.Color.from_rgb(0, 175, 220),
            timestamp=datetime.now()
        )
        embed.set_footer(text="Projekt Szczecin RP — Weryfikacja")

        view = VerifyCheckActionView(
            discord_id=interaction.user.id,
            roblox_nick=nick,
            kod=kod,
            channel_id=interaction.channel_id
        )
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
            await interaction.response.send_message("❌ To nie jest Twój panel weryfikacyjny!", ephemeral=True)
            return

        await interaction.response.defer(thinking=True, ephemeral=True)

        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                async with session.post(
                    "https://users.roblox.com/v1/usernames/users",
                    json={"usernames": [self.roblox_nick], "excludeBannedUsers": False}
                ) as resp:
                    if resp.status != 200:
                        await interaction.followup.send("❌ Problem z połączeniem do Roblox API. Spróbuj za chwilę.", ephemeral=True)
                        return
                    data = await resp.json()
                    if not data.get("data"):
                        await interaction.followup.send(f"❌ Nie znaleziono gracza o nicku `{self.roblox_nick}` na Robloxie!", ephemeral=True)
                        return
                    roblox_user_id = data["data"][0]["id"]

                async with session.get(f"https://users.roblox.com/v1/users/{roblox_user_id}") as resp:
                    if resp.status != 200:
                        await interaction.followup.send("❌ Nie udało się pobrać opisu profilu Roblox.", ephemeral=True)
                        return
                    user_data = await resp.json()
                    opis = user_data.get("description", "") or ""
        except Exception:
            await interaction.followup.send("❌ Przekroczono czas połączenia z Robloxem. Spróbuj ponownie.", ephemeral=True)
            return

        if self.kod in opis:
            zweryfikowani[str(self.discord_id)] = self.roblox_nick
            zapisz_wszystko()

            komunikat_roli = ""
            if interaction.guild and isinstance(interaction.user, discord.Member):
                rola_do_nadania = pobierz_role_weryfikacji(
                    interaction.guild,
                    self.channel_id or interaction.channel_id
                )
                if rola_do_nadania:
                    try:
                        await interaction.user.add_roles(rola_do_nadania, reason="Weryfikacja Roblox - Projekt Szczecin RP")
                        komunikat_roli = f"\nNadano rolę: {rola_do_nadania.mention}!"
                    except discord.Forbidden:
                        komunikat_roli = f"\n⚠️ Przesuń rolę bota wyżej niż rolę {rola_do_nadania.mention} w ustawieniach serwera."
                else:
                    komunikat_roli = "\n⚠️ Nie ustawiono ani nie znaleziono roli weryfikacji na serwerze."

            embed = discord.Embed(
                title="✅ Zweryfikowano Pomyślnie!",
                description=f"Twoje konto Discord zostało powiązane z kontem Roblox **{self.roblox_nick}**.{komunikat_roli}",
                color=discord.Color.from_rgb(46, 204, 113)
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.followup.send(
                f"❌ Nie znaleziono kodu `{self.kod}` w Twoim Bio na Robloxie!\n"
                f"Wklej kod do opisu profilu Roblox, zapisz i kliknij ponownie.",
                ephemeral=True
            )


class VerifyPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Zweryfikuj się", style=discord.ButtonStyle.green, custom_id="szczecin_zweryfikuj_btn")
    async def zweryfikuj_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(VerifyCodeModal())


def buduj_embed_weryfikacji(rola: Optional[discord.Role] = None) -> discord.Embed:
    info_roli = f"\nNadawana rola po weryfikacji: {rola.mention}" if rola else ""
    embed = discord.Embed(
        title="Zweryfikuj Się",
        description=(
            "Aby się zweryfikować kliknij w **Zielony przycisk** pod tym panelem!\n\n"
            "Witaj na serwerze **Projekt Szczecin RP**.\n"
            f"Po weryfikacji otrzymasz rolę oraz pełny dostęp do miasta.{info_roli}"
        ),
        color=discord.Color.from_rgb(0, 175, 220),
        timestamp=datetime.now()
    )
    embed.set_thumbnail(url=BANER_SZCZECIN)
    embed.set_image(url=BANER_SZCZECIN)
    embed.set_footer(text="Projekt Szczecin RP • System Weryfikacji")
    return embed


@bot.tree.command(name="weryfikacja", description="Wyświetla panel weryfikacji i ustawia rolę nadawaną po weryfikacji")
@app_commands.describe(rola="Rola nadawana po pomyślnej weryfikacji (np. @Obywatel)")
async def weryfikacja_cmd(interaction: discord.Interaction, rola: Optional[discord.Role] = None):
    if not sprawdz_uprawnienie_roli(interaction, "weryfikacja"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return

    if rola and interaction.guild:
        role_weryfikacji[f"guild:{interaction.guild.id}"] = rola.id
        if interaction.channel_id:
            role_weryfikacji[f"channel:{interaction.channel_id}"] = rola.id
        zapisz_wszystko()

    aktywna_rola = rola or pobierz_role_weryfikacji(interaction.guild, interaction.channel_id)
    await interaction.response.send_message(
        embed=buduj_embed_weryfikacji(aktywna_rola),
        view=VerifyPanelView(),
        ephemeral=False
    )


@bot.tree.command(name="weryfikacja-panel", description="Wysyła panel weryfikacji na wskazany kanał i ustawia rolę")
@app_commands.describe(
    kanal="Wybierz kanał, na który wysłać panel",
    rola="Rola nadawana po pomyślnej weryfikacji (np. @Obywatel)"
)
async def weryfikacja_panel_cmd(
    interaction: discord.Interaction,
    kanal: discord.TextChannel,
    rola: Optional[discord.Role] = None
):
    if not sprawdz_uprawnienie_roli(interaction, "weryfikacja-panel"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return

    if rola and interaction.guild:
        role_weryfikacji[f"guild:{interaction.guild.id}"] = rola.id
        role_weryfikacji[f"channel:{kanal.id}"] = rola.id
        zapisz_wszystko()

    aktywna_rola = rola or pobierz_role_weryfikacji(interaction.guild, kanal.id)
    await interaction.response.defer(ephemeral=True)
    try:
        async for msg in kanal.history(limit=20):
            if msg.author == bot.user:
                try:
                    await msg.delete()
                except Exception:
                    pass
        await kanal.send(embed=buduj_embed_weryfikacji(aktywna_rola), view=VerifyPanelView())
        opis_roli = f" (rola: {aktywna_rola.mention})" if aktywna_rola else ""
        await interaction.followup.send(f"✅ Wysłano panel weryfikacji na {kanal.mention}{opis_roli}.", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"❌ Błąd: {e}", ephemeral=True)


# ==========================================
# 2. POWITANIA I ODLOTY (/powitanie, /odloty)
# ==========================================
@bot.tree.command(name="powitanie", description="Ustawia kanał powitań dla nowych osób na serwerze")
@app_commands.describe(kanal="Kanał, na którym mają pojawiać się powitania")
async def powitanie_cmd(interaction: discord.Interaction, kanal: discord.TextChannel):
    if not sprawdz_uprawnienie_roli(interaction, "powitanie"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    baza["kanal_powitan"] = kanal.id
    zapisz_baze(baza)
    await interaction.response.send_message(f"✅ Ustawiono kanał powitań na {kanal.mention}.", ephemeral=True)


@bot.tree.command(name="odloty", description="Ustawia kanał pożegnań/odlotów osób wychodzących z serwera")
@app_commands.describe(kanal="Kanał, na którym mają pojawiać się odloty")
async def odloty_cmd(interaction: discord.Interaction, kanal: discord.TextChannel):
    if not sprawdz_uprawnienie_roli(interaction, "odloty"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    baza["kanal_odlotow"] = kanal.id
    zapisz_baze(baza)
    await interaction.response.send_message(f"✅ Ustawiono kanał odlotów na {kanal.mention}.", ephemeral=True)


# ==========================================
# 3. DOWÓD OSOBISTY (/dowod -> PANEL Z GUZIKIEM -> FORMULARZ, WIDOCZNY TYLKO DLA SIEBIE)
# ==========================================
class DowodModal(discord.ui.Modal, title="Urząd Miasta Szczecin RP — Dowód Osobisty"):
    imie_nazwisko = discord.ui.TextInput(
        label="Imię i Nazwisko",
        placeholder="Np. Grzegorz Brzęczyszczykiewicz",
        max_length=80,
        required=True
    )
    data_urodzenia = discord.ui.TextInput(
        label="Data urodzenia",
        placeholder="Np. 06.07.1999",
        max_length=20,
        required=True
    )
    plec = discord.ui.TextInput(
        label="Płeć",
        placeholder="Np. mężczyzna / kobieta",
        max_length=25,
        required=True
    )
    roblox_nick = discord.ui.TextInput(
        label="Profil Roblox (Twój login Roblox)",
        placeholder="Np. noob200razy",
        max_length=50,
        required=True
    )
    obywatelstwo = discord.ui.TextInput(
        label="Obywatelstwo",
        placeholder="Np. Polskie",
        default="Polskie",
        max_length=40,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=True)

        uid = str(interaction.user.id)
        istniejacy = baza_dowodow.get(uid) if isinstance(baza_dowodow.get(uid), dict) else None

        if istniejacy and istniejacy.get("nr_dowodu"):
            nr_dowodu = istniejacy["nr_dowodu"]
            wydanie = int(istniejacy.get("wydanie", 1))
            punkty_karne = int(istniejacy.get("punkty_karne", 0))
            kategorie_prawka = str(istniejacy.get("kategorie_prawka", "") or "")
            pozwolenie_bron = bool(istniejacy.get("pozwolenie_bron", False))
        else:
            istniejace_numery = {
                d.get("nr_dowodu") for d in baza_dowodow.values() if isinstance(d, dict)
            }
            nr_dowodu = f"PL-RP-{random.randint(100000, 999999)}"
            while nr_dowodu in istniejace_numery:
                nr_dowodu = f"PL-RP-{random.randint(100000, 999999)}"
            wydanie = int(baza.get("licznik_wydan", 1))
            baza["licznik_wydan"] = wydanie + 1
            punkty_karne = 0
            kategorie_prawka = ""
            pozwolenie_bron = False

        login_clean = self.roblox_nick.value.strip().lstrip("@")
        profil = {
            "imie_nazwisko": self.imie_nazwisko.value.strip(),
            "data_urodzenia": self.data_urodzenia.value.strip(),
            "plec": self.plec.value.strip().lower(),
            "roblox_nick": login_clean,
            "obywatelstwo": self.obywatelstwo.value.strip(),
            "nr_dowodu": nr_dowodu,
            "punkty_karne": punkty_karne,
            "kategorie_prawka": kategorie_prawka,
            "pozwolenie_bron": pozwolenie_bron,
            "wydanie": wydanie,
            "discord_name": interaction.user.name
        }
        baza_dowodow[uid] = profil
        zapisz_wszystko()

        embed = buduj_embed_dowodu(profil, interaction.user)
        await interaction.followup.send(embed=embed, ephemeral=True)


class DowodPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🪪 Wyrób dowód osobisty", style=discord.ButtonStyle.green, custom_id="szczecin_dowod_btn")
    async def open_panel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DowodModal())


def buduj_embed_panelu_dowodu() -> discord.Embed:
    embed = discord.Embed(
        title="🏛️ URZĄD MIEJSKI W SZCZECIN RP",
        description=(
            "Witaj obywatelu!\n\n"
            "Chcesz legalnie zamieszkać, podjąć pracę lub podróżować po Szczecinie? "
            "Musisz posiadać oficjalny dokument tożsamości.\n\n"
            "👇 **Kliknij zielony przycisk poniżej, aby wypełnić wniosek i odebrać swój dowód!**"
        ),
        color=discord.Color.from_rgb(241, 196, 15)
    )
    embed.set_footer(text="System Obywatelski Szczecin RP")
    return embed


@bot.tree.command(name="dowod", description="Wyświetla panel Urzędu Miejskiego z przyciskiem wyrabiania dowodu")
async def dowod_cmd(interaction: discord.Interaction):
    if not sprawdz_uprawnienie_roli(interaction, "dowod"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.send_message(embed=buduj_embed_panelu_dowodu(), view=DowodPanelView(), ephemeral=False)


# ==========================================
# 4. PANEL POLICJI (/panel_policji) -> KANAŁ BAZY DANYCH / MANDATÓW
# ==========================================
class PolicjaSprawdzModal(discord.ui.Modal, title="Policja — Sprawdź Obywatela"):
    login_roblox = discord.ui.TextInput(
        label="Nick Roblox (lub Discord) obywatela",
        placeholder="Np. noob200razy",
        max_length=50,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=True)
        nick_wpisany = self.login_roblox.value.strip().lstrip("@")
        status, uid, profil = sprawdz_obywatela_po_nicku(interaction.guild, nick_wpisany)

        if status == "nie_znaleziono":
            await interaction.followup.send(
                f"❌ Nie znaleziono w bazie dowodów osoby o nicku `{nick_wpisany}`.",
                ephemeral=True
            )
            return

        if status == "brak_dowodu" or not profil or not uid:
            await interaction.followup.send(
                f"❌ Osoba `{nick_wpisany}` **nie posiada wyrobionego dowodu osobistego**!",
                ephemeral=True
            )
            return

        member = interaction.guild.get_member(int(uid)) if interaction.guild and uid.isdigit() else None
        embed = buduj_embed_dowodu(profil, member)
        embed.add_field(name="👮 Sprawdził", value=interaction.user.mention, inline=False)

        await wyslij_do_bazy_lub_odpowiedz(
            interaction=interaction,
            embed=embed,
            komunikat_sukcesu=f"✅ Wysłano dowód obywatela `{profil.get('roblox_nick')}` do bazy danych",
            fallback_ephemeral=True
        )


class PolicjaMandatModal(discord.ui.Modal, title="Policja — Wystaw Mandat"):
    login_roblox = discord.ui.TextInput(
        label="Nick Roblox (lub Discord) obywatela",
        placeholder="Np. noob200razy",
        max_length=50,
        required=True
    )
    kwota_mandatu = discord.ui.TextInput(
        label="Kwota mandatu",
        placeholder="Np. 1500 PLN",
        max_length=30,
        required=True
    )
    punkty_karne = discord.ui.TextInput(
        label="Punkty karne (0-24)",
        placeholder="Np. 6",
        max_length=2,
        required=True
    )
    powod = discord.ui.TextInput(
        label="Powód",
        style=discord.TextStyle.paragraph,
        placeholder="Opisz wykroczenie / powód wystawienia mandatu...",
        max_length=400,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=True)
        try:
            dodane_pkt = int(self.punkty_karne.value.strip())
            if dodane_pkt < 0 or dodane_pkt > 24:
                raise ValueError
        except ValueError:
            await interaction.followup.send("❌ Punkty karne muszą być liczbą od **0** do **24**!", ephemeral=True)
            return

        nick_wpisany = self.login_roblox.value.strip().lstrip("@")
        status, uid, profil = sprawdz_obywatela_po_nicku(interaction.guild, nick_wpisany)
        if status == "nie_znaleziono":
            await interaction.followup.send(
                f"❌ Nie znaleziono w bazie dowodów osoby o nicku `{nick_wpisany}`!",
                ephemeral=True
            )
            return
        if status == "brak_dowodu" or not uid or not profil:
            await interaction.followup.send(
                f"❌ Osoba `{nick_wpisany}` **nie posiada dowodu osobistego**!",
                ephemeral=True
            )
            return

        obecne_pkt = int(profil.get("punkty_karne", 0))
        nowe_pkt = min(24, obecne_pkt + dodane_pkt)
        profil["punkty_karne"] = nowe_pkt
        baza_dowodow[uid] = profil
        zapisz_wszystko()

        member = interaction.guild.get_member(int(uid)) if interaction.guild and uid.isdigit() else None
        wzmianka = member.mention if member else f"**{profil.get('roblox_nick')}**"
        ostrzezenie = "\n🚨 **PRZEKROCZONO LIMIT 24 PKT — UPRAWNIENIA ZAWIESZONE!**" if nowe_pkt >= 24 else ""

        embed = discord.Embed(
            title="🚓 MANDAT KARNY — POLICJA SZCZECIN RP",
            description=f"Wystawiono oficjalny mandat karny dla {wzmianka}.{ostrzezenie}",
            color=discord.Color.from_rgb(231, 76, 60),
            timestamp=datetime.now()
        )
        embed.add_field(name="👤 Obywatel", value=f"**{profil.get('imie_nazwisko')}** (`{profil.get('roblox_nick')}`)", inline=True)
        embed.add_field(name="🆔 Nr dowodu", value=f"`{profil.get('nr_dowodu')}`", inline=True)
        embed.add_field(name="💸 Kwota mandatu", value=f"**{self.kwota_mandatu.value.strip()}**", inline=True)
        embed.add_field(name="⚠️ Punkty karne", value=f"+{dodane_pkt} pkt (Łącznie: **{nowe_pkt} / 24 pkt**)", inline=True)
        embed.add_field(name="📝 Powód", value=self.powod.value.strip(), inline=False)
        embed.set_footer(text=f"Wystawił funkcjonariusz: {interaction.user.display_name}")

        await wyslij_do_bazy_lub_odpowiedz(
            interaction=interaction,
            embed=embed,
            content=member.mention if member else None,
            komunikat_sukcesu="✅ Wystawiono mandat i wysłano do bazy danych / mandatów",
            fallback_ephemeral=False
        )


class PolicjaWyczyscPunktyModal(discord.ui.Modal, title="Policja — Wyczyść Punkty Karne"):
    login_roblox = discord.ui.TextInput(
        label="Nick Roblox (lub Discord) obywatela",
        placeholder="Np. noob200razy",
        max_length=50,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=False)
        nick_wpisany = self.login_roblox.value.strip().lstrip("@")
        status, uid, profil = sprawdz_obywatela_po_nicku(interaction.guild, nick_wpisany)
        if status != "ok" or not uid or not profil:
            await interaction.followup.send(
                f"❌ Nie znaleziono dowodu dla osoby `{nick_wpisany}`!",
                ephemeral=True
            )
            return

        profil["punkty_karne"] = 0
        baza_dowodow[uid] = profil
        zapisz_wszystko()

        embed = discord.Embed(
            title="✅ WYCZYSZCZONO PUNKTY KARNE",
            description=(
                f"Obywatelowi **{profil.get('imie_nazwisko')}** (`{profil.get('roblox_nick')}`) wyzerowano wszystkie punkty karne.\n"
                f"Aktualny stan: **0 / 24 pkt** (Aktywne uprawnienia)."
            ),
            color=discord.Color.green(),
            timestamp=datetime.now()
        )
        embed.set_footer(text=f"Wyczyścił: {interaction.user.display_name}")
        await interaction.followup.send(embed=embed)


class PolicjaNadajBronModal(discord.ui.Modal, title="Policja — Nadaj Pozwolenie na Broń"):
    login_roblox = discord.ui.TextInput(
        label="Nick Roblox (lub Discord) obywatela",
        placeholder="Np. noob200razy",
        max_length=50,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=False)
        nick_wpisany = self.login_roblox.value.strip().lstrip("@")
        status, uid, profil = sprawdz_obywatela_po_nicku(interaction.guild, nick_wpisany)
        if status != "ok" or not uid or not profil:
            await interaction.followup.send(
                f"❌ Nie znaleziono dowodu dla osoby `{nick_wpisany}`!",
                ephemeral=True
            )
            return

        profil["pozwolenie_bron"] = True
        baza_dowodow[uid] = profil
        zapisz_wszystko()

        embed = discord.Embed(
            title="🔫 NADANO POZWOLENIE NA BROŃ",
            description=f"Obywatel **{profil.get('imie_nazwisko')}** (`{profil.get('roblox_nick')}`) otrzymał licencję na broń.",
            color=discord.Color.green(),
            timestamp=datetime.now()
        )
        embed.set_footer(text=f"Funkcjonariusz: {interaction.user.display_name}")
        await interaction.followup.send(embed=embed)


class PolicjaUsunBronModal(discord.ui.Modal, title="Policja — Usuń Pozwolenie na Broń"):
    login_roblox = discord.ui.TextInput(
        label="Nick Roblox (lub Discord) obywatela",
        placeholder="Np. noob200razy",
        max_length=50,
        required=True
    )
    powod = discord.ui.TextInput(
        label="Powód odebrania licencji",
        placeholder="Np. Nielegalne użycie broni",
        default="Naruszenie przepisów",
        max_length=200,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=False)
        nick_wpisany = self.login_roblox.value.strip().lstrip("@")
        status, uid, profil = sprawdz_obywatela_po_nicku(interaction.guild, nick_wpisany)
        if status != "ok" or not uid or not profil:
            await interaction.followup.send(
                f"❌ Nie znaleziono dowodu dla osoby `{nick_wpisany}`!",
                ephemeral=True
            )
            return

        profil["pozwolenie_bron"] = False
        baza_dowodow[uid] = profil
        zapisz_wszystko()

        embed = discord.Embed(
            title="🚫 ODEBRANO POZWOLENIE NA BROŃ",
            description=(
                f"Obywatelowi **{profil.get('imie_nazwisko')}** (`{profil.get('roblox_nick')}`) odebrano pozwolenie na broń.\n"
                f"**Powód:** {self.powod.value.strip()}"
            ),
            color=discord.Color.red(),
            timestamp=datetime.now()
        )
        embed.set_footer(text=f"Funkcjonariusz: {interaction.user.display_name}")
        await interaction.followup.send(embed=embed)


class PolicjaPrawoJazdyModal(discord.ui.Modal, title="Policja — Nadaj Prawo Jazdy"):
    login_roblox = discord.ui.TextInput(
        label="Nick Roblox (lub Discord) obywatela",
        placeholder="Np. noob200razy",
        max_length=50,
        required=True
    )
    kategorie = discord.ui.TextInput(
        label="Kategorie prawa jazdy",
        placeholder="Np. B lub A, B, C",
        default="B",
        max_length=40,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=False)
        nick_wpisany = self.login_roblox.value.strip().lstrip("@")
        status, uid, profil = sprawdz_obywatela_po_nicku(interaction.guild, nick_wpisany)
        if status != "ok" or not uid or not profil:
            await interaction.followup.send(
                f"❌ Nie znaleziono dowodu dla osoby `{nick_wpisany}`!",
                ephemeral=True
            )
            return

        profil["kategorie_prawka"] = self.kategorie.value.strip().upper()
        baza_dowodow[uid] = profil
        zapisz_wszystko()

        embed = discord.Embed(
            title="🪪 NADANO PRAWO JAZDY",
            description=f"Obywatel **{profil.get('imie_nazwisko')}** (`{profil.get('roblox_nick')}`) uzyskał prawo jazdy kat. **{profil['kategorie_prawka']}**.",
            color=discord.Color.green(),
            timestamp=datetime.now()
        )
        embed.set_footer(text=f"Funkcjonariusz: {interaction.user.display_name}")
        await interaction.followup.send(embed=embed)


class PolicjaSprawdzAutoModal(discord.ui.Modal, title="CEPIK — Sprawdź Pojazd"):
    rejestracja = discord.ui.TextInput(
        label="Tablica rejestracyjna (z gry)",
        placeholder="Np. ZS 1234A",
        max_length=20,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=True)
        szukana = self.rejestracja.value.strip().upper().replace(" ", "")
        znalezione = None
        wlasciciel_uid = None

        for uid, auta in baza_pojazdow.items():
            if isinstance(auta, dict):
                for _, dane in auta.items():
                    if isinstance(dane, dict):
                        rej_db = str(dane.get("rejestracja", "")).upper().replace(" ", "")
                        if rej_db == szukana:
                            znalezione = dane
                            wlasciciel_uid = uid
                            break
            if znalezione:
                break

        if not znalezione:
            await interaction.followup.send(
                f"❌ Brak pojazdu o tablicy rejestracyjnej `{self.rejestracja.value.strip().upper()}` w bazie CEPIK Szczecin RP.",
                ephemeral=True
            )
            return

        profil_wlasciciela = baza_dowodow.get(wlasciciel_uid, {}) if isinstance(baza_dowodow.get(wlasciciel_uid), dict) else {}
        imie_wl = profil_wlasciciela.get("imie_nazwisko", znalezione.get("wlasciciel", "Nieznany"))
        roblox_wl = profil_wlasciciela.get("roblox_nick", "Brak dowodu")
        nr_dowodu_wl = profil_wlasciciela.get("nr_dowodu", "Brak")

        embed = discord.Embed(
            title="🚔 CEPIK SZCZECIN RP — KONTROLA POJAZDU",
            description="Informacja z bazy danych widoczna wyłącznie dla Ciebie.",
            color=discord.Color.from_rgb(52, 152, 219),
            timestamp=datetime.now()
        )
        embed.add_field(name="🏷️ Tablica rejestracyjna", value=f"`{znalezione.get('rejestracja')}`", inline=True)
        embed.add_field(name="🚘 Marka i model", value=f"`{znalezione.get('marka')} {znalezione.get('model')}`", inline=True)
        embed.add_field(name="🎨 Kolor", value=f"`{znalezione.get('kolor')}`", inline=True)
        embed.add_field(name="👤 Właściciel", value=f"**{imie_wl}**", inline=True)
        embed.add_field(name="🕹️ Login Roblox", value=f"`{roblox_wl}`", inline=True)
        embed.add_field(name="🆔 Nr dowodu", value=f"`{nr_dowodu_wl}`", inline=True)
        embed.set_footer(text="Projekt Szczecin RP • Baza Pojazdów")

        await interaction.followup.send(embed=embed, ephemeral=True)


class PolicjaPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    def _sprawdz_dostep(self, interaction: discord.Interaction) -> bool:
        return sprawdz_uprawnienie_roli(interaction, "panel_policji")

    @discord.ui.button(label="🔍 Sprawdź obywatela", style=discord.ButtonStyle.blurple, row=0, custom_id="szczecin_pol_sprawdz")
    async def sprawdz_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._sprawdz_dostep(interaction):
            await interaction.response.send_message("❌ Nie masz uprawnień do korzystania z Panelu Policji!", ephemeral=True)
            return
        await interaction.response.send_modal(PolicjaSprawdzModal())

    @discord.ui.button(label="🚓 Wystaw mandat", style=discord.ButtonStyle.danger, row=0, custom_id="szczecin_pol_mandat")
    async def mandat_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._sprawdz_dostep(interaction):
            await interaction.response.send_message("❌ Nie masz uprawnień do korzystania z Panelu Policji!", ephemeral=True)
            return
        await interaction.response.send_modal(PolicjaMandatModal())

    @discord.ui.button(label="🧹 Wyczyść punkty", style=discord.ButtonStyle.secondary, row=0, custom_id="szczecin_pol_punkty")
    async def punkty_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._sprawdz_dostep(interaction):
            await interaction.response.send_message("❌ Nie masz uprawnień do korzystania z Panelu Policji!", ephemeral=True)
            return
        await interaction.response.send_modal(PolicjaWyczyscPunktyModal())

    @discord.ui.button(label="🔫 Nadaj broń", style=discord.ButtonStyle.green, row=1, custom_id="szczecin_pol_nadaj_bron")
    async def nadaj_bron_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._sprawdz_dostep(interaction):
            await interaction.response.send_message("❌ Nie masz uprawnień do korzystania z Panelu Policji!", ephemeral=True)
            return
        await interaction.response.send_modal(PolicjaNadajBronModal())

    @discord.ui.button(label="🚫 Usuń broń", style=discord.ButtonStyle.danger, row=1, custom_id="szczecin_pol_usun_bron")
    async def usun_bron_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._sprawdz_dostep(interaction):
            await interaction.response.send_message("❌ Nie masz uprawnień do korzystania z Panelu Policji!", ephemeral=True)
            return
        await interaction.response.send_modal(PolicjaUsunBronModal())

    @discord.ui.button(label="🪪 Nadaj prawo jazdy", style=discord.ButtonStyle.green, row=1, custom_id="szczecin_pol_prawko")
    async def prawko_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._sprawdz_dostep(interaction):
            await interaction.response.send_message("❌ Nie masz uprawnień do korzystania z Panelu Policji!", ephemeral=True)
            return
        await interaction.response.send_modal(PolicjaPrawoJazdyModal())

    @discord.ui.button(label="🚔 Sprawdź auto (CEPIK)", style=discord.ButtonStyle.blurple, row=2, custom_id="szczecin_pol_auto")
    async def auto_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._sprawdz_dostep(interaction):
            await interaction.response.send_message("❌ Nie masz uprawnień do korzystania z Panelu Policji!", ephemeral=True)
            return
        await interaction.response.send_modal(PolicjaSprawdzAutoModal())


@bot.tree.command(name="panel_policji", description="Wysyła Panel Policji oraz ustawia kanał bazy danych / mandatów")
@app_commands.describe(
    kanal="Kanał, na którym ma wyświetlić się panel policji (domyślnie obecny)",
    baza_danych="Kanał bazy danych / mandatów (tam trafią dowody po sprawdzeniu i mandaty)"
)
async def panel_policji_cmd(
    interaction: discord.Interaction,
    kanal: Optional[discord.TextChannel] = None,
    baza_danych: Optional[discord.TextChannel] = None
):
    if not sprawdz_uprawnienie_roli(interaction, "panel_policji"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return

    cel = kanal or interaction.channel
    if not isinstance(cel, discord.TextChannel):
        await interaction.response.send_message("❌ Nieprawidłowy kanał.", ephemeral=True)
        return

    if baza_danych and interaction.guild:
        kanaly_bazy_policji[f"panel:{cel.id}"] = baza_danych.id
        kanaly_bazy_policji[f"guild:{interaction.guild.id}"] = baza_danych.id
        zapisz_wszystko()

    aktywna_baza = baza_danych or pobierz_kanal_bazy_policji(interaction)
    info_bazy = f"\n📁 **Baza danych / mandaty:** {aktywna_baza.mention}" if aktywna_baza else "\n📁 **Baza danych / mandaty:** brak (nie wybrano kanału `baza_danych`)"

    embed = discord.Embed(
        title="🚓 KOMENDA MIEJSKA POLICJI — SZCZECIN RP",
        description=(
            "Witaj w systemie policyjnym **MDT / CEPIK Szczecin RP**.\n"
            "Wyszukiwanie obywateli przeszukuje bazę dowodów po nicku z Robloxa (lub Discorda)."
            f"{info_bazy}\n\n"
            "• 🔍 **Sprawdź obywatela** — wysyła dowód obywatela do bazy danych\n"
            "• 🚓 **Wystaw mandat** — wysyła mandat do bazy danych / mandatów (0–24 pkt)\n"
            "• 🧹 **Wyczyść punkty** — wyzerowanie punktów karnych obywatela\n"
            "• 🔫 **Nadaj broń** / 🚫 **Usuń broń** — zarządzanie pozwoleniem na broń\n"
            "• 🪪 **Nadaj prawo jazdy** — wpisanie kategorii prawa jazdy\n"
            "• 🚔 **Sprawdź auto (CEPIK)** — kontrola tablicy rejestracyjnej"
        ),
        color=discord.Color.from_rgb(25, 65, 145),
        timestamp=datetime.now()
    )
    embed.set_thumbnail(url=BANER_SZCZECIN)
    embed.set_footer(text="Komenda Miejska Policji • Projekt Szczecin RP")

    await cel.send(embed=embed, view=PolicjaPanelView())
    potwierdzenie = f"✅ Wysłano Panel Policji na {cel.mention}."
    if aktywna_baza:
        potwierdzenie += f" Baza danych / mandaty: {aktywna_baza.mention}."
    await interaction.response.send_message(potwierdzenie, ephemeral=True)


@bot.tree.command(name="sprawdz_auto", description="[POLICJA] Sprawdza pojazd po tablicy rejestracyjnej (widoczne tylko dla Ciebie)")
@app_commands.describe(rejestracja="Numer rejestracyjny z gry (np. ZS 1234A)")
async def sprawdz_auto_cmd(interaction: discord.Interaction, rejestracja: str):
    if not sprawdz_uprawnienie_roli(interaction, "sprawdz_auto"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return

    await interaction.response.defer(thinking=True, ephemeral=True)
    szukana = rejestracja.strip().upper().replace(" ", "")
    znalezione = None
    wlasciciel_uid = None

    for uid, auta in baza_pojazdow.items():
        if isinstance(auta, dict):
            for _, dane in auta.items():
                if isinstance(dane, dict):
                    rej_db = str(dane.get("rejestracja", "")).upper().replace(" ", "")
                    if rej_db == szukana:
                        znalezione = dane
                        wlasciciel_uid = uid
                        break
        if znalezione:
            break

    if not znalezione:
        await interaction.followup.send(
            f"❌ Brak pojazdu o tablicy rejestracyjnej `{rejestracja.strip().upper()}` w bazie CEPIK Szczecin RP.",
            ephemeral=True
        )
        return

    profil_wlasciciela = baza_dowodow.get(wlasciciel_uid, {}) if isinstance(baza_dowodow.get(wlasciciel_uid), dict) else {}
    imie_wl = profil_wlasciciela.get("imie_nazwisko", znalezione.get("wlasciciel", "Nieznany"))
    roblox_wl = profil_wlasciciela.get("roblox_nick", "Brak dowodu")
    nr_dowodu_wl = profil_wlasciciela.get("nr_dowodu", "Brak")

    embed = discord.Embed(
        title="🚔 CEPIK SZCZECIN RP — KONTROLA POJAZDU",
        description="Informacja z bazy danych widoczna wyłącznie dla Ciebie.",
        color=discord.Color.from_rgb(52, 152, 219),
        timestamp=datetime.now()
    )
    embed.add_field(name="🏷️ Tablica rejestracyjna", value=f"`{znalezione.get('rejestracja')}`", inline=True)
    embed.add_field(name="🚘 Marka i model", value=f"`{znalezione.get('marka')} {znalezione.get('model')}`", inline=True)
    embed.add_field(name="🎨 Kolor", value=f"`{znalezione.get('kolor')}`", inline=True)
    embed.add_field(name="👤 Właściciel", value=f"**{imie_wl}**", inline=True)
    embed.add_field(name="🕹️ Login Roblox", value=f"`{roblox_wl}`", inline=True)
    embed.add_field(name="🆔 Nr dowodu", value=f"`{nr_dowodu_wl}`", inline=True)
    embed.set_footer(text="Projekt Szczecin RP • Baza Pojazdów")

    await interaction.followup.send(embed=embed, ephemeral=True)


@bot.tree.command(name="usun_pojazd", description="[URZĄD / ADMIN] Usuwa zarejestrowany pojazd po numerze rejestracyjnym")
@app_commands.describe(rejestracja="Numer rejestracyjny pojazdu do usunięcia")
async def usun_pojazd_cmd(interaction: discord.Interaction, rejestracja: str):
    if not sprawdz_uprawnienie_roli(interaction, "usun_pojazd"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return

    await interaction.response.defer(thinking=True, ephemeral=True)
    szukana = rejestracja.strip().upper().replace(" ", "")
    usunieto = False
    opis_auta = ""

    for uid, auta in list(baza_pojazdow.items()):
        if isinstance(auta, dict):
            for slot, dane in list(auta.items()):
                if isinstance(dane, dict):
                    rej_db = str(dane.get("rejestracja", "")).upper().replace(" ", "")
                    if rej_db == szukana:
                        opis_auta = f"{dane.get('marka')} {dane.get('model')} (`{dane.get('rejestracja')}`)"
                        del baza_pojazdow[uid][slot]
                        usunieto = True
                        break
        if usunieto:
            break

    if not usunieto:
        await interaction.followup.send(
            f"❌ Nie znaleziono zarejestrowanego pojazdu o tablicy `{rejestracja.strip().upper()}`.",
            ephemeral=True
        )
        return

    zapisz_wszystko()
    await interaction.followup.send(f"✅ Usunięto pojazd {opis_auta} z bazy rejestracji.", ephemeral=True)


# ==========================================
# 5. REJESTRACJA POJAZDÓW (/rejestracja -> PANEL Z GUZIKIEM -> FORMULARZ)
# ==========================================
class RejestracjaModal(discord.ui.Modal, title="Rejestracja Pojazdu — Szczecin RP"):
    marka = discord.ui.TextInput(label="Marka pojazdu", placeholder="Np. BMW", max_length=50, required=True)
    model = discord.ui.TextInput(label="Model pojazdu", placeholder="Np. M3", max_length=50, required=True)
    kolor = discord.ui.TextInput(label="Kolor pojazdu", placeholder="Np. Czarny", max_length=30, required=True)
    rejestracja = discord.ui.TextInput(label="Numer rejestracyjny (z gry)", placeholder="Np. ZS 1234A", max_length=20, required=True)
    slot_auta = discord.ui.TextInput(
        label="Numer slotu pojazdu (1, 2 lub 3)",
        placeholder="Wpisz 1, 2 albo 3",
        default="1",
        max_length=1,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True, ephemeral=False)

        slot = self.slot_auta.value.strip()
        if slot not in ["1", "2", "3"]:
            await interaction.followup.send("❌ Numer slotu musi wynosić **1**, **2** lub **3**!", ephemeral=True)
            return

        uid = str(interaction.user.id)
        if uid not in baza_dowodow or not isinstance(baza_dowodow.get(uid), dict):
            await interaction.followup.send(
                "❌ Najpierw wyrób dowód osobisty przez `/dowod`, zanim zarejestrujesz pojazd!",
                ephemeral=True
            )
            return

        nr_rej = self.rejestracja.value.strip().upper()
        szukana = nr_rej.replace(" ", "")

        for _, auta in baza_pojazdow.items():
            if isinstance(auta, dict):
                for _, dane in auta.items():
                    if isinstance(dane, dict) and str(dane.get("rejestracja", "")).upper().replace(" ", "") == szukana:
                        await interaction.followup.send(
                            f"❌ Tablica rejestracyjna `{nr_rej}` jest już zarejestrowana!",
                            ephemeral=True
                        )
                        return

        if uid not in baza_pojazdow or not isinstance(baza_pojazdow[uid], dict):
            baza_pojazdow[uid] = {}

        if slot in baza_pojazdow[uid]:
            await interaction.followup.send(
                f"❌ Masz już zarejestrowany pojazd na slocie **#{slot}**!",
                ephemeral=True
            )
            return

        profil = baza_dowodow[uid]
        baza_pojazdow[uid][slot] = {
            "marka": self.marka.value.strip(),
            "model": self.model.value.strip(),
            "kolor": self.kolor.value.strip(),
            "rejestracja": nr_rej,
            "wlasciciel": profil.get("imie_nazwisko", interaction.user.display_name)
        }
        zapisz_wszystko()

        embed = discord.Embed(
            title="🚗 WYDZIAŁ KOMUNIKACJI — REJESTRACJA POJAZDU",
            description=f"Pomyślnie zarejestrowano pojazd w bazie miasta **Szczecin RP** (Slot #{slot}).",
            color=discord.Color.from_rgb(46, 204, 113),
            timestamp=datetime.now()
        )
        embed.add_field(name="🏷️ Tablica rejestracyjna", value=f"`{nr_rej}`", inline=True)
        embed.add_field(name="🚘 Marka i model", value=f"`{self.marka.value.strip()} {self.model.value.strip()}`", inline=True)
        embed.add_field(name="🎨 Kolor", value=f"`{self.kolor.value.strip()}`", inline=True)
        embed.add_field(name="👤 Właściciel", value=f"**{profil.get('imie_nazwisko')}** (`{profil.get('roblox_nick')}`)", inline=False)
        embed.set_footer(text="Urząd Miasta Szczecin RP • Wydział Komunikacji")

        await interaction.followup.send(embed=embed)


class RejestracjaPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🚗 Zarejestruj pojazd", style=discord.ButtonStyle.green, custom_id="szczecin_rejestracja_btn")
    async def open_panel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RejestracjaModal())


def buduj_embed_panelu_rejestracji() -> discord.Embed:
    embed = discord.Embed(
        title="🚗 WYDZIAŁ RUCHU DROGOWEGO — SZCZECIN RP",
        description=(
            "Kupiłeś nowy samochód i potrzebujesz blach? Rejestracja pojazdu jest obowiązkowa dla każdego kierowcy!\n\n"
            "👇 **Kliknij zielony przycisk poniżej, aby wypełnić kartę rejestracyjną auta!**"
        ),
        color=discord.Color.from_rgb(46, 204, 113)
    )
    embed.set_footer(text="System Pojazdów Szczecin RP")
    return embed


@bot.tree.command(name="rejestracja", description="Wyświetla panel Wydziału Ruchu Drogowego z przyciskiem rejestracji auta")
async def rejestracja_cmd(interaction: discord.Interaction):
    if not sprawdz_uprawnienie_roli(interaction, "rejestracja"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.send_message(embed=buduj_embed_panelu_rejestracji(), view=RejestracjaPanelView(), ephemeral=False)


# ==========================================
# 6. M-OBYWATEL (DOWÓD + PUNKTY + PRAWO JAZDY + BROŃ + AUTA)
# ==========================================
@bot.tree.command(name="m-obywatel", description="Wyświetla Twój dowód, punkty karne, prawo jazdy, broń i pojazdy")
async def m_obywatel_cmd(interaction: discord.Interaction):
    if not sprawdz_uprawnienie_roli(interaction, "m-obywatel"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return

    uid = str(interaction.user.id)
    profil = baza_dowodow.get(uid) if isinstance(baza_dowodow.get(uid), dict) else None
    if not profil:
        await interaction.response.send_message(
            "❌ Nie posiadasz jeszcze wyrobionego dowodu osobistego! Użyj komendy `/dowod`.",
            ephemeral=True
        )
        return

    embed = buduj_embed_dowodu(profil, interaction.user)
    auta = baza_pojazdow.get(uid, {})
    lista_aut = []
    if isinstance(auta, dict):
        for slot in ["1", "2", "3"]:
            if slot in auta and isinstance(auta[slot], dict):
                a = auta[slot]
                lista_aut.append(f"• Pojazd #{slot}: `{a['rejestracja']}` — {a['marka']} {a['model']} ({a['kolor']})")

    embed.add_field(
        name="🚘 Zarejestrowane pojazdy",
        value="\n".join(lista_aut) if lista_aut else "Brak zarejestrowanych pojazdów",
        inline=False
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


# ==========================================
# 7. OGŁOSZENIA, REGULAMIN, WIADOMOŚĆ, AKTYWNOŚĆ, ANKIETA, NAGRANIA, PARTNERSTWO, WYNIKI PODAŃ
# ==========================================
@bot.tree.command(name="ogloszenia", description="Wysyła ładnie sformatowane ogłoszenie serwera")
@app_commands.describe(tytul="Tytuł ogłoszenia", tresc="Treść ogłoszenia", kanal="Opcjonalny kanał", ping="Opcjonalna wzmianka")
async def ogloszenia_cmd(
    interaction: discord.Interaction,
    tytul: str,
    tresc: str,
    kanal: Optional[discord.TextChannel] = None,
    ping: str = ""
):
    if not sprawdz_uprawnienie_roli(interaction, "ogloszenia"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    cel = kanal or interaction.channel
    if not isinstance(cel, discord.TextChannel):
        await interaction.followup.send("❌ Nieprawidłowy kanał.", ephemeral=True)
        return
    embed = discord.Embed(title=f"📢 OGŁOSZENIE — {tytul.upper()}", description=tresc, color=discord.Color.gold(), timestamp=datetime.now())
    embed.set_image(url=BANER_SZCZECIN)
    embed.set_footer(text=f"Projekt Szczecin RP • Autor: {interaction.user.display_name}")
    await cel.send(content=ping.strip() or None, embed=embed)
    await interaction.followup.send(f"✅ Wysłano ogłoszenie na {cel.mention}.", ephemeral=True)


@bot.tree.command(name="regulamin", description="Wysyła estetyczny regulamin serwera Projekt Szczecin RP")
@app_commands.describe(tytul="Tytuł regulaminu", zasady="Treść zasad", kanal="Opcjonalny kanał")
async def regulamin_cmd(
    interaction: discord.Interaction,
    tytul: str = "REGULAMIN SERWERA — PROJEKT SZCZECIN RP",
    zasady: str = "1. Szanuj innych graczy oraz administrację.\n2. Zakaz trollingu i cheatów.",
    kanal: Optional[discord.TextChannel] = None
):
    if not sprawdz_uprawnienie_roli(interaction, "regulamin"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    cel = kanal or interaction.channel
    if not isinstance(cel, discord.TextChannel):
        await interaction.followup.send("❌ Nieprawidłowy kanał.", ephemeral=True)
        return
    embed = discord.Embed(title=f"📜 {tytul}", description=zasady, color=discord.Color.blue(), timestamp=datetime.now())
    embed.set_thumbnail(url=BANER_SZCZECIN)
    embed.set_footer(text="Projekt Szczecin RP • Zasady Miasta")
    await cel.send(embed=embed)
    await interaction.followup.send(f"✅ Wysłano regulamin na {cel.mention}.", ephemeral=True)


@bot.tree.command(name="wiadomosc", description="Wysyła ładną wiadomość przez bota")
@app_commands.describe(tresc="Treść wiadomości", tytul="Opcjonalny nagłówek", kanal="Opcjonalny kanał")
async def wiadomosc_cmd(
    interaction: discord.Interaction,
    tresc: str,
    tytul: str = "",
    kanal: Optional[discord.TextChannel] = None
):
    if not sprawdz_uprawnienie_roli(interaction, "wiadomosc"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    cel = kanal or interaction.channel
    if not isinstance(cel, discord.TextChannel):
        await interaction.followup.send("❌ Nieprawidłowy kanał.", ephemeral=True)
        return
    embed = discord.Embed(title=f"💬 {tytul}" if tytul.strip() else None, description=tresc, color=discord.Color.from_rgb(0, 175, 220), timestamp=datetime.now())
    embed.set_footer(text=f"Projekt Szczecin RP • {interaction.user.display_name}")
    await cel.send(embed=embed)
    await interaction.followup.send(f"✅ Wysłano wiadomość na {cel.mention}.", ephemeral=True)


@bot.tree.command(name="aktywnosc", description="Wysyła panel sprawdzania aktywności z reakcjami emotek")
@app_commands.describe(opis="Treść sprawdzania aktywności", kanal="Opcjonalny kanał", ping="Opcjonalna wzmianka")
async def aktywnosc_cmd(
    interaction: discord.Interaction,
    opis: str = "Sprawdzamy aktywność na serwerze! Zareaguj emotką:",
    kanal: Optional[discord.TextChannel] = None,
    ping: str = ""
):
    if not sprawdz_uprawnienie_roli(interaction, "aktywnosc"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    cel = kanal or interaction.channel
    if not isinstance(cel, discord.TextChannel):
        await interaction.followup.send("❌ Nieprawidłowy kanał.", ephemeral=True)
        return
    embed = discord.Embed(
        title="⚡ SPRAWDZANIE AKTYWNOŚCI — PROJEKT SZCZECIN RP",
        description=f"{opis.strip()}\n\n✅ — **Jestem / Wbijam na sesję**\n⏳ — **Będę później**\n❌ — **Nie dam rady**",
        color=discord.Color.purple(),
        timestamp=datetime.now()
    )
    embed.set_footer(text=f"Projekt Szczecin RP • Sprawdza: {interaction.user.display_name}")
    msg = await cel.send(content=ping.strip() or None, embed=embed)
    for emotka in ["✅", "⏳", "❌"]:
        try:
            await msg.add_reaction(emotka)
        except Exception:
            pass
    await interaction.followup.send(f"✅ Wysłano aktywność na {cel.mention}.", ephemeral=True)


@bot.tree.command(name="ankieta", description="Tworzy ankietę z dwiema opcjami (Opcja 1 i Opcja 2)")
@app_commands.describe(pytanie="Pytanie ankiety", opcja1="Opcja 1", opcja2="Opcja 2", kanal="Opcjonalny kanał")
async def ankieta_cmd(
    interaction: discord.Interaction,
    pytanie: str,
    opcja1: str,
    opcja2: str,
    kanal: Optional[discord.TextChannel] = None
):
    if not sprawdz_uprawnienie_roli(interaction, "ankieta"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    cel = kanal or interaction.channel
    if not isinstance(cel, discord.TextChannel):
        await interaction.followup.send("❌ Nieprawidłowy kanał.", ephemeral=True)
        return
    embed = discord.Embed(title="📊 ANKIETA — PROJEKT SZCZECIN RP", description=f"**{pytanie}**\n\n1️⃣ **{opcja1}**\n2️⃣ **{opcja2}**", color=discord.Color.teal(), timestamp=datetime.now())
    msg = await cel.send(embed=embed)
    for r in ["1️⃣", "2️⃣"]:
        try:
            await msg.add_reaction(r)
        except Exception:
            pass
    await interaction.followup.send(f"✅ Opublikowano ankietę na {cel.mention}.", ephemeral=True)


@bot.tree.command(name="nagrania", description="Publikuje powiadomienie o nowym filmie lub trwającym live")
@app_commands.describe(typ="Film czy live", nazwa_kanalu="Nazwa kanału", link="Link do nagrania/live", kanal="Opcjonalny kanał Discord")
@app_commands.choices(typ=[
    app_commands.Choice(name="Nowy film", value="film"),
    app_commands.Choice(name="Aktualnie live", value="live")
])
async def nagrania_cmd(
    interaction: discord.Interaction,
    typ: app_commands.Choice[str],
    nazwa_kanalu: str,
    link: str,
    kanal: Optional[discord.TextChannel] = None
):
    if not sprawdz_uprawnienie_roli(interaction, "nagrania"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    cel = kanal or interaction.channel
    if not isinstance(cel, discord.TextChannel):
        await interaction.followup.send("❌ Nieprawidłowy kanał.", ephemeral=True)
        return
    if typ.value == "live":
        tytul = f"🔴 LIVE — {nazwa_kanalu.strip()}"
        opis = f"Na kanale **{nazwa_kanalu.strip()}** trwa aktualnie **LIVE** z **Projekt Szczecin RP**!\n\n🔗 {link.strip()}"
        kolor = discord.Color.red()
    else:
        tytul = f"🎬 NOWY FILM — {nazwa_kanalu.strip()}"
        opis = f"Kanał **{nazwa_kanalu.strip()}** wrzucił nowy film z **Projekt Szczecin RP**!\n\n🔗 {link.strip()}"
        kolor = discord.Color.orange()
    embed = discord.Embed(title=tytul, description=opis, color=kolor, timestamp=datetime.now())
    await cel.send(embed=embed)
    await interaction.followup.send(f"✅ Wysłano powiadomienie na {cel.mention}.", ephemeral=True)


@bot.tree.command(name="partnerstwo", description="Wysyła wiadomość partnerską z opisem i linkiem")
@app_commands.describe(wiadomosc="Opis partnerstwa", link_serwera="Link do serwera", nazwa_partnera="Nazwa partnera", kanal="Opcjonalny kanał")
async def partnerstwo_cmd(
    interaction: discord.Interaction,
    wiadomosc: str,
    link_serwera: str,
    nazwa_partnera: str = "Serwer Partnerski",
    kanal: Optional[discord.TextChannel] = None
):
    if not sprawdz_uprawnienie_roli(interaction, "partnerstwo"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    cel = kanal or interaction.channel
    if not isinstance(cel, discord.TextChannel):
        await interaction.followup.send("❌ Nieprawidłowy kanał.", ephemeral=True)
        return
    embed = discord.Embed(
        title=f"🤝 PARTNERSTWO — {nazwa_partnera.strip()}",
        description=f"**Projekt Szczecin RP** nawiązał współpracę partnerską!\n\n{wiadomosc.strip()}\n\n🔗 **Dołącz:** {link_serwera.strip()}",
        color=discord.Color.green(),
        timestamp=datetime.now()
    )
    embed.set_thumbnail(url=BANER_SZCZECIN)
    await cel.send(embed=embed)
    await interaction.followup.send(f"✅ Wysłano partnerstwo na {cel.mention}.", ephemeral=True)


@bot.tree.command(name="wyniki-podan", description="Ogłasza wynik podania (Pozytywny/Negatywny, Etap 1/2, punkty)")
@app_commands.describe(kandydat="Kandydat", wynik="Wynik", etap="Etap", punkty="Punkty", wystawil="Kto wystawił", kanal="Opcjonalny kanał")
@app_commands.choices(
    wynik=[app_commands.Choice(name="Pozytywny", value="Pozytywny"), app_commands.Choice(name="Negatywny", value="Negatywny")],
    etap=[app_commands.Choice(name="Etap pierwszy", value="Etap pierwszy"), app_commands.Choice(name="Etap drugi", value="Etap drugi")]
)
async def wyniki_podan_cmd(
    interaction: discord.Interaction,
    kandydat: discord.Member,
    wynik: app_commands.Choice[str],
    etap: app_commands.Choice[str],
    punkty: int,
    wystawil: str = "",
    kanal: Optional[discord.TextChannel] = None
):
    if not sprawdz_uprawnienie_roli(interaction, "wyniki-podan"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    cel = kanal or interaction.channel
    if not isinstance(cel, discord.TextChannel):
        await interaction.followup.send("❌ Nieprawidłowy kanał.", ephemeral=True)
        return
    czy_poz = wynik.value == "Pozytywny"
    embed = discord.Embed(
        title="📋 WYNIKI PODAŃ — PROJEKT SZCZECIN RP",
        color=discord.Color.green() if czy_poz else discord.Color.red(),
        timestamp=datetime.now()
    )
    embed.add_field(name="👤 Komu", value=f"{kandydat.mention}", inline=False)
    embed.add_field(name="📌 Wynik", value=f"{'✅' if czy_poz else '❌'} **{wynik.value}**", inline=True)
    embed.add_field(name="🏁 Etap", value=f"**{etap.value}**", inline=True)
    embed.add_field(name="⭐ Punkty", value=f"**{punkty} pkt**", inline=True)
    embed.add_field(name="✍️ Kto wystawił", value=f"**{wystawil.strip() or interaction.user.display_name}**", inline=False)
    await cel.send(content=kandydat.mention, embed=embed)
    await interaction.followup.send(f"✅ Wysłano wynik podania na {cel.mention}.", ephemeral=True)


# ==========================================
# 8. UPRAWNIENIA RÓL (/admin-role) ORAZ TICKETY
# ==========================================
@bot.tree.command(name="admin-role", description="Nadaje wybranym rolom pozwolenie na używanie danej komendy")
@app_commands.describe(
    komenda="Wybierz komendę, dla której ustawiasz pozwolenie",
    rola1="Pierwsza rola z pozwoleniem",
    rola2="Opcjonalna druga rola",
    rola3="Opcjonalna trzecia rola",
    wyczysc="Ustaw True, aby usunąć wcześniejsze role z tej komendy"
)
@app_commands.choices(komenda=[
    app_commands.Choice(name="/weryfikacja", value="weryfikacja"),
    app_commands.Choice(name="/weryfikacja-panel", value="weryfikacja-panel"),
    app_commands.Choice(name="/powitanie", value="powitanie"),
    app_commands.Choice(name="/odloty", value="odloty"),
    app_commands.Choice(name="/dowod", value="dowod"),
    app_commands.Choice(name="/rejestracja", value="rejestracja"),
    app_commands.Choice(name="/m-obywatel", value="m-obywatel"),
    app_commands.Choice(name="/panel_policji", value="panel_policji"),
    app_commands.Choice(name="/sprawdz_auto", value="sprawdz_auto"),
    app_commands.Choice(name="/usun_pojazd", value="usun_pojazd"),
    app_commands.Choice(name="/ogloszenia", value="ogloszenia"),
    app_commands.Choice(name="/regulamin", value="regulamin"),
    app_commands.Choice(name="/wiadomosc", value="wiadomosc"),
    app_commands.Choice(name="/aktywnosc", value="aktywnosc"),
    app_commands.Choice(name="/ankieta", value="ankieta"),
    app_commands.Choice(name="/nagrania", value="nagrania"),
    app_commands.Choice(name="/partnerstwo", value="partnerstwo"),
    app_commands.Choice(name="/wyniki-podan", value="wyniki-podan"),
    app_commands.Choice(name="/ticket", value="ticket")
])
async def admin_role_cmd(
    interaction: discord.Interaction,
    komenda: app_commands.Choice[str],
    rola1: discord.Role,
    rola2: Optional[discord.Role] = None,
    rola3: Optional[discord.Role] = None,
    wyczysc: bool = False
):
    if not sprawdz_uprawnienie_roli(interaction, "admin-role"):
        await interaction.response.send_message("❌ Tylko rola `@bot.dev` może zarządzać pozwoleniami komend!", ephemeral=True)
        return

    nazwa = komenda.value
    if wyczysc or nazwa not in uprawnienia_rol:
        uprawnienia_rol[nazwa] = []

    for r in [rola1, rola2, rola3]:
        if r and r.id not in uprawnienia_rol[nazwa]:
            uprawnienia_rol[nazwa].append(r.id)

    zapisz_wszystko()

    mentions = ", ".join(f"<@&{rid}>" for rid in uprawnienia_rol[nazwa])
    await interaction.response.send_message(
        f"✅ Zapisano pozwolenia dla `/{nazwa}`.\n"
        f"• Role z dostępem: {mentions}\n"
        f"• Dodatkowo zawsze dostęp ma rola: `@{NAZWA_ROLI_DEV}`",
        ephemeral=True
    )


class TicketManageView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🛡️ Przejmij", style=discord.ButtonStyle.blurple, custom_id="szczecin_ticket_claim_btn")
    async def claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not isinstance(interaction.user, discord.Member) or not (
            interaction.user.guild_permissions.manage_messages
            or interaction.user.guild_permissions.administrator
            or czy_ma_role_dev(interaction.user)
        ):
            await interaction.response.send_message("❌ Tylko administracja lub `@bot.dev` może przejąć ticket!", ephemeral=True)
            return
        button.disabled = True
        button.label = f"Przejęte przez {interaction.user.display_name}"
        button.style = discord.ButtonStyle.secondary
        if interaction.message:
            await interaction.message.edit(view=self)
        await interaction.response.send_message(f"🛡️ Ticket przejęty przez {interaction.user.mention}.", ephemeral=False)

    @discord.ui.button(label="🔒 Zamknij", style=discord.ButtonStyle.danger, custom_id="szczecin_ticket_close_btn")
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🔒 Zamykanie kanału za 3 sekundy...", ephemeral=True)
        await discord.utils.sleep_until(datetime.now() + timedelta(seconds=3))
        try:
            if interaction.channel:
                await interaction.channel.delete()
        except Exception:
            pass


class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🎫 Otwórz Ticket", style=discord.ButtonStyle.green, custom_id="szczecin_ticket_open_btn")
    async def open_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        await interaction.response.defer(thinking=True, ephemeral=True)

        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        }
        if interaction.guild.me:
            overwrites[interaction.guild.me] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        for role in interaction.guild.roles:
            if (
                role.permissions.manage_channels
                or role.permissions.administrator
                or role.name.lower().lstrip("@") == NAZWA_ROLI_DEV.lower().lstrip("@")
            ):
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        try:
            kanal = await interaction.guild.create_text_channel(f"ticket-{interaction.user.name}", overwrites=overwrites)
            embed = discord.Embed(
                title="🎫 TICKET — PROJEKT SZCZECIN RP",
                description=f"Witaj {interaction.user.mention}! Opisz dokładnie swój problem lub sprawę.",
                color=discord.Color.gold(),
                timestamp=datetime.now()
            )
            await kanal.send(content=interaction.user.mention, embed=embed, view=TicketManageView())
            await interaction.followup.send(f"✅ Utworzono ticket: {kanal.mention}", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Nie udało się utworzyć ticketa: {e}", ephemeral=True)


@bot.tree.command(name="ticket", description="Wysyła panel ticketów na wskazany kanał")
@app_commands.describe(kanal="Kanał docelowy")
async def ticket_cmd(interaction: discord.Interaction, kanal: discord.TextChannel):
    if not sprawdz_uprawnienie_roli(interaction, "ticket"):
        await interaction.response.send_message("❌ Nie masz pozwolenia do użycia tej komendy!", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    embed = discord.Embed(
        title="🎫 CENTRUM WSPARCIA — PROJEKT SZCZECIN RP",
        description="Potrzebujesz pomocy lub kontaktu z administracją? Kliknij przycisk poniżej.",
        color=discord.Color.from_rgb(212, 175, 55)
    )
    try:
        async for msg in kanal.history(limit=20):
            if msg.author == bot.user:
                try:
                    await msg.delete()
                except Exception:
                    pass
        await kanal.send(embed=embed, view=TicketPanelView())
        await interaction.followup.send(f"✅ Wysłano panel ticketów na {kanal.mention}.", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"❌ Błąd: {e}", ephemeral=True)


if __name__ == "__main__":
    bot.run(TOKEN)
