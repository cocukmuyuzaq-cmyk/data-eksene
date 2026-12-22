# bot.py
import os
import io
import base64
import traceback
import asyncio
import discord
from discord.ext import commands
from playwright.async_api import async_playwright

TOKEN = os.getenv("TOKEN")
YETKILI_ROL_ID = 1581564306204397749
BASE_URL = "https://panelabi-52345.top"

PANEL_EMAIL = "bright-wolf298@lumenbay.info"
PANEL_PASSWORD = "yunaisbest"

HEADLESS = True

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)

sorgu_lock = asyncio.Lock()

# GLOBAL TARAYICI & SEKMELER
_pw = None
_browser = None
_context = None
_tabs = {} # Açık sekmeleri tutar (slug: page)

# Menü Elemanları (URL'ler eklendi)
MENU_ITEMS = [
    ("Lise Vesika Sorgu", "lisevesikasorgu", "Vesika ve öğrenci bilgisi"),
    ("Seri No Sorgu", "serinosorgu", "Seri no sorgulama"),
    ("Güncel Adres Sorgu", "gunceladressorgu", "Güncel adres bilgisi"),
    ("Meslek Sorgu", "mesleksorgu", "Meslek bilgisi"),
    ("Şirket / Ünvan Sorgu", "unvansorgu", "Şirket ve ünvan"),
    ("Plaka Sorgu", "plakasorgu", "Plaka sorgulama"),
    ("Parsel Sorgu", "parselsorgu", "Parsel sorgulama"),
    ("Tapu Sorgu", "tapusorgu", "Tapu kaydı"),
]


@bot.event
async def on_ready():
    print(f"DEBUG: {bot.user} olarak Discord'a bağlandı! (ID: {bot.user.id})")
    bot.loop.create_task(_hazirla())


def _has_role(member):
    return member and any(r.id == YETKILI_ROL_ID for r in getattr(member, "roles", []))


async def _hazirla():
    global _pw, _browser, _context
    if _browser is not None and _browser.is_connected():
        return

    print("DEBUG: Tarayıcı başlatılıyor (ilk sefer)...")
    _pw = await async_playwright().start()
    _browser = await _pw.chromium.launch(
        headless=HEADLESS,
        args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
    )
    _context = await _browser.new_context(locale="tr-TR", viewport={"width": 1280, "height": 900})

    # Login için ilk sekme
    login_page = await _context.new_page()
    await login_page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
    await _login_yap(login_page)
    await login_page.close()

    # Sorgu sekmelerini açık bırak
    print("DEBUG: Sorgu sekmeleri açılıyor...")
    for slug in ["lisevesikasorgu", "serinosorgu", "gunceladressorgu", "plakasorgu"]:
        p = await _context.new_page()
        await p.goto(f"{BASE_URL}/{slug}", wait_until="domcontentloaded", timeout=30000)
        _tabs[slug] = p
        print(f"DEBUG: Sekme hazır: {slug}")

    print("DEBUG: Tüm sekmeler hazır ve açık.")


async def _sayfa_al(slug):
    if _browser is None or not _browser.is_connected():
        await _hazirla()

    if slug not in _tabs or _tabs[slug].is_closed():
        print(f"DEBUG: {slug} sekmesi kapalı, yeni açılıyor...")
        p = await _context.new_page()
        await p.goto(f"{BASE_URL}/{slug}", wait_until="domcontentloaded", timeout=30000)
        _tabs[slug] = p
    return _tabs[slug]


async def _login_yap(page):
    print("DEBUG: Login kontrol ediliyor...")
    try:
        email_inp = page.locator('input[name="email"], input[type="email"], input[name="username"], input[placeholder*="mail"]').first
        if await email_inp.count() == 0:
            return False
        await email_inp.fill(PANEL_EMAIL)
        pw_inp = page.locator('input[name="password"], input[type="password"]').first
        await pw_inp.fill(PANEL_PASSWORD)
        
        btn = page.locator('button[type="submit"], button:has-text("Giriş"), button:has-text("Login")').first
        if await btn.count() > 0:
            await btn.click()
        else:
            await pw_inp.press("Enter")
            
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except:
            pass
        await asyncio.sleep(1)
        return True
    except Exception as e:
        print(f"DEBUG: Login hatası: {e}")
        return False


async def _ip_bul(page):
    try:
        return await page.evaluate("""async () => {
            try { const r = await fetch('https://api.ipify.org?format=json'); const j = await r.json(); return j.ip; } catch (e) { return null; }
        }""")
    except:
        return None


async def _hizli_sorgu(tc, slug):
    page = await _sayfa_al(slug)
    print(f"DEBUG: Sorgu başladı -> {slug} | TC={tc}")

    inp = page.locator('input[name="txttc"], #tc').first
    await inp.wait_for(state="visible", timeout=5000)
    await inp.fill(tc)
    await inp.dispatch_event("input")
    await inp.dispatch_event("change")

    btn = page.locator("#submitSearchText")
    if await btn.count() > 0:
        await btn.first.click()
    else:
        await inp.press("Enter")

    try:
        await page.wait_for_selector("table tbody tr, img[src^='data:image']", timeout=8000)
    except:
        pass

    kayitlar = []
    rows = await page.query_selector_all("table tbody tr")
    for tr in rows:
        cells = await tr.query_selector_all("td")
        if len(cells) >= 2:
            vals = [(await c.inner_text()).strip() for c in cells]
            kayitlar.append(vals)

    vesika = None
    imgs = await page.eval_on_selector_all("img", "els => els.map(e => e.src)")
    for src in imgs:
        if src and src.startswith("data:image"):
            vesika = src
            break
            
    ip = await _ip_bul(page)
    return kayitlar, vesika, ip


# --- PREMIUM EMBED OLUŞTURUCU ---
def create_premium_embed(tc, kayitlar, vesika, ip, author_name, slug_label):
    # Renk paleti (Modern mor/mavi)
    embed = discord.Embed(
        title=f"🔍 {slug_label} Sonucu",
        description=f"> **Sorgulanan Değer:** `{tc}`",
        color=0x8b5cf6, # VIP Mor tonu
        timestamp=discord.utils.utcnow()
    )
    
    if kayitlar:
        # Eğer vesika sorgusuysa (11+ sütun) özel alanlar
        if slug_label == "Lise Vesika Sorgu" and len(kayitlar[0]) >= 11:
            vals = kayitlar[0]
            embed.add_field(name="👤 Ad Soyad", value=f"```{vals[1]}```", inline=True)
            embed.add_field(name="⚧ Cinsiyet", value=f"```{vals[2]}```", inline=True)
            embed.add_field(name="📅 Doğum Tarihi", value=f"```{vals[3]}```", inline=True)
            embed.add_field(name="📍 Doğum Yeri", value=f"```{vals[4]}```", inline=True)
            embed.add_field(name="👩 Anne Adı", value=f"```{vals[5]}```", inline=True)
            embed.add_field(name="👨 Baba Adı", value=f"```{vals[6]}```", inline=True)
            embed.add_field(name="🏫 Okul", value=f"```{vals[7]}```", inline=False)
            embed.add_field(name="🏷️ Sınıf / No", value=f"```{vals[8]} / {vals[9]}```", inline=True)
            embed.add_field(name="🏆 Başarı Puanı", value=f"```{vals[10]}```", inline=True)
            embed.add_field(name="📊 OBP", value=f"```{vals[11] if len(vals)>11 else '-'}```", inline=True)
        else:
            # Diğer sorgular için genel tablo görünümü
            icerik = ""
            for i, vals in enumerate(kayitlar[:8]): # İlk 8 satır
                satir = " | ".join([v for v in vals if v][:4]) # İlk 4 dolu sütun
                if satir:
                    icerik += f"`{i+1}.` {satir}\n"
            if icerik:
                embed.add_field(name="📄 Sonuçlar", value=icerik[:1024], inline=False)

    files = []
    if vesika:
        header, b64 = vesika.split(",", 1)
        files.append(discord.File(io.BytesIO(base64.b64decode(b64)), filename=f"{tc}.jpg"))
        embed.set_image(url=f"attachment://{tc}.jpg")

    # Footer & Author
    embed.set_author(name=f"Sorgulayan: {author_name}", icon_url="https://cdn.discordapp.com/embed/avatars/0.png")
    embed.set_footer(text=f"🌐 IP: {ip or 'Gizli'} • Panelabi VIP", icon_url="https://panelabi-52345.top/assets/img/favicon.png")

    return embed, files


class MenuSelect(discord.ui.Select):
    def __init__(self):
        options = [discord.SelectOption(label=label, value=slug, description=desc) for label, slug, desc in MENU_ITEMS]
        super().__init__(placeholder="🔍 Sorgu türü seçin...", options=options)

    async def callback(self, interaction: discord.Interaction):
        if not _has_role(interaction.user):
            return await interaction.response.send_message("❌ Yetkiniz yok.", ephemeral=True)

        slug = self.values[0]
        label = next((l for l, s, d in MENU_ITEMS if s == slug), slug)
        await interaction.response.send_message(f"🔢 **{label}** için TC / değer girin:", ephemeral=True)

        def check(m): return m.author.id == interaction.user.id and m.channel.id == interaction.channel.id
        try:
            msg = await bot.wait_for("message", check=check, timeout=30.0)
        except asyncio.TimeoutError:
            return await interaction.followup.send("⏰ Zaman aşımı.", ephemeral=True)

        tc = msg.content.strip()
        await msg.delete()

        bekleme = await interaction.followup.send(f"⏳ `{tc}` sorgulanıyor...")

        async with sorgu_lock:
            try:
                kayitlar, vesika, ip = await _hizli_sorgu(tc, slug)

                if not kayitlar and not vesika:
                    return await bekleme.edit(content=f"ℹ️ `{tc}` için kayıt bulunamadı.")

                embed, files = create_premium_embed(tc, kayitlar, vesika, ip, str(interaction.user), label)
                await bekleme.delete()
                
                if files:
                    await interaction.followup.send(embed=embed, files=files)
                else:
                    await interaction.followup.send(embed=embed)

            except Exception as e:
                print(traceback.format_exc())
                await bekleme.edit(content=f"❌ Hata: {e}")


class MenuView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(MenuSelect())


@bot.command(name="sorgula")
@commands.guild_only()
async def sorgula_cmd(ctx, tc: str = None):
    member = ctx.author if isinstance(ctx.author, discord.Member) else ctx.guild.get_member(ctx.author.id)
    if not _has_role(member): return await ctx.send("❌ Yetkiniz yok.")
    if not tc or len(tc) < 5: return await ctx.send("❌ Geçerli değer girin.")

    async with sorgu_lock:
        bekleme = await ctx.send(f"⏳ `{tc}` sorgulanıyor...")
        try:
            kayitlar, vesika, ip = await _hizli_sorgu(tc, "lisevesikasorgu")
            if not kayitlar and not vesika:
                return await bekleme.edit(content=f"ℹ️ `{tc}` için kayıt bulunamadı.")

            embed, files = create_premium_embed(tc, kayitlar, vesika, ip, str(ctx.author), "Lise Vesika Sorgu")
            await bekleme.delete()
            
            if files:
                await ctx.send(embed=embed, files=files)
            else:
                await ctx.send(embed=embed)
        except Exception as e:
            await bekleme.edit(content=f"❌ Hata: {e}")


@bot.command(name="menu")
@commands.guild_only()
async def menu_cmd(ctx):
    member = ctx.author if isinstance(ctx.author, discord.Member) else ctx.guild.get_member(ctx.author.id)
    if not _has_role(member): return await ctx.send("❌ Yetkiniz yok.")
    embed = discord.Embed(
        title="📊 VIP Sorgulama Menüsü",
        description="Aşağıdaki menüden bir sorgulama türü seçin. Sistem arka planda sekmeleri açık tuttuğu için çok hızlıdır.",
        color=0x8b5cf6
    )
    await ctx.send(embed=embed, view=MenuView())


if __name__ == "__main__":
    bot.run(TOKEN)
