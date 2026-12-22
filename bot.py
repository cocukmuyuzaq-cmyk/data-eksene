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

# Global tarayıcı (hızlı sorgu için sürekli açık)
_pw = None
_browser = None
_context = None
_page = None

# Menü: (Etiket, URL slug, Açıklama)
MENU_ITEMS = [
    ("Lise Vesika Sorgu", "lisevesikasorgu", "TC ile vesika ve öğrenci bilgisi"),
    ("Seri No Sorgu", "serinosorgu", "TC ile seri no sorgulama"),
    ("Güncel Adres Sorgu", "gunceladressorgu", "TC ile güncel adres"),
    ("Meslek Sorgu", "mesleksorgu", "TC ile meslek bilgisi"),
    ("Şirket / Ünvan Sorgu", "unvansorgu", "TC ile şirket/ünvan"),
    ("Plaka Sorgu", "plakasorgu", "Plaka ile araç sorgulama"),
    ("Parsel Sorgu", "parselsorgu", "Parsel sorgulama"),
    ("Tapu Sorgu", "tapusorgu", "Tapu kaydı sorgulama"),
    ("Adres Sorgulama", "adressorgu", "Adres kaydı"),
    ("Hane Sorgulama", "hanesorgu", "Hane bilgisi"),
    ("Bina Sorgulama", "binasorgu", "Bina bilgisi"),
    ("Köy Sorgulama", "koymahallesorgu", "Köy/Mahalle kaydı"),
]


@bot.event
async def on_ready():
    print(f"DEBUG: {bot.user} olarak Discord'a bağlandı! (ID: {bot.user.id})")
    bot.loop.create_task(_ensure_browser())


def _has_role(member):
    return member and any(r.id == YETKILI_ROL_ID for r in getattr(member, "roles", []))


async def _ensure_browser():
    global _pw, _browser, _context, _page
    if _browser is not None and _browser.is_connected():
        return _page

    print("DEBUG: Tarayıcı başlatılıyor (ilk sefer)...")
    _pw = await async_playwright().start()
    _browser = await _pw.chromium.launch(
        headless=HEADLESS,
        args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
    )
    _context = await _browser.new_context(locale="tr-TR", viewport={"width": 1280, "height": 900})
    _page = await _context.new_page()
    print("DEBUG: Tarayıcı hazır.")
    return _page


async def _login_if_needed(page):
    """Zaten giriş yapılmışsa hızlıca true döner, değilse login yapar."""
    try:
        if await page.locator('a[href*="logout"], a[href*="profile"], #sidebar').count() > 0:
            return True
    except Exception:
        pass

    print("DEBUG: Login yapılıyor...")
    try:
        email_inp = page.locator(
            'input[name="email"], input[type="email"], input[name="username"], input[placeholder*="mail"], input[placeholder*="E-posta"]'
        ).first
        if await email_inp.count() == 0:
            return False

        await email_inp.fill(PANEL_EMAIL)
        pw_inp = page.locator(
            'input[name="password"], input[type="password"], input[placeholder*="şifre"], input[placeholder*="Şifre"]'
        ).first
        await pw_inp.fill(PANEL_PASSWORD)

        btn = page.locator(
            'button[type="submit"], input[type="submit"], button:has-text("Giriş"), button:has-text("Login"), button:has-text("GİRİŞ")'
        ).first
        if await btn.count() > 0:
            await btn.click()
        else:
            await pw_inp.press("Enter")

        try:
            await page.wait_for_load_state("domcontentloaded", timeout=10000)
        except Exception:
            pass
        await asyncio.sleep(1)
        print("DEBUG: Login tamamlandı.")
        return True
    except Exception as e:
        print(f"DEBUG: Login hatası: {e}")
        return False


async def _ip_bul(page):
    try:
        return await page.evaluate("""async () => {
            try {
                const r = await fetch('https://api.ipify.org?format=json');
                const j = await r.json();
                return j.ip;
            } catch (e) { return null; }
        }""")
    except Exception:
        return None


async def _hizli_sorgu(page, url_slug, tc):
    """Hızlı sorgu: input doldur, span tıkla, sonucu bekle."""
    full_url = f"{BASE_URL}/{url_slug}"
    print(f"DEBUG: Sorgu -> {full_url} | {tc}")

    # 1. Sayfaya git (zaten paneldeysek ve aynı URL ise direkt devam)
    current_url = page.url or ""
    if url_slug not in current_url:
        try:
            await page.goto(full_url, wait_until="domcontentloaded", timeout=15000)
        except Exception as e:
            print(f"DEBUG: goto uyarı: {e}")

    # 2. Login kontrol
    await _login_if_needed(page)
    if url_slug not in (page.url or ""):
        try:
            await page.goto(full_url, wait_until="domcontentloaded", timeout=15000)
        except Exception:
            pass

    # 3. Input doldur
    inp = page.locator('input[name="txttc"], #tc, input[name="tc"], input[placeholder*="TC"]').first
    await inp.wait_for(state="visible", timeout=8000)
    await inp.fill(tc)
    await inp.dispatch_event("input")
    await inp.dispatch_event("change")

    # 4. Butona bas (span#submitSearchText öncelikli)
    btn = page.locator("#submitSearchText")
    if await btn.count() > 0:
        await btn.first.click()
    else:
        btn2 = page.locator('button:has-text("Sorgula"), button[type="submit"]')
        if await btn2.count() > 0:
            await btn2.first.click()
        else:
            await inp.press("Enter")

    # 5. Sonuç gelir gelmez oku (wait_for_selector ile hızlı bekleme)
    try:
        await page.wait_for_selector("table tbody tr, img[src^='data:image'], .alert", timeout=10000)
    except Exception:
        pass

    # 6. Tablo satırlarını oku
    kayitlar = []
    rows = await page.query_selector_all("table tbody tr")
    for tr in rows:
        cells = await tr.query_selector_all("td")
        if len(cells) >= 2:
            vals = [(await c.inner_text()).strip() for c in cells]
            kayitlar.append(vals)

    # 7. Vesika
    vesika = None
    imgs = await page.eval_on_selector_all("img", "els => els.map(e => e.src)")
    for src in imgs:
        if src and src.startswith("data:image"):
            vesika = src
            break

    # 8. Mesaj (kayıt yoksa)
    mesaj = ""
    if not kayitlar and not vesika:
        try:
            mesaj = (await page.inner_text("body"))[:200]
        except Exception:
            pass

    ip = await _ip_bul(page)
    return kayitlar, vesika, ip, mesaj


class MenuSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label=label, value=value, description=desc[:50])
            for label, value, desc in MENU_ITEMS
        ]
        super().__init__(placeholder="🔍 Bir sorgulama türü seçin...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if not _has_role(interaction.user):
            return await interaction.response.send_message("❌ Yetkiniz yok.", ephemeral=True)

        url_slug = self.values[0]
        label = next((l for l, v, d in MENU_ITEMS if v == url_slug), url_slug)

        await interaction.response.send_message(
            f"🔢 **{label}** için TC / değer girin:", ephemeral=True
        )

        def check(m):
            return m.author.id == interaction.user.id and m.channel.id == interaction.channel.id and len(m.content.strip()) >= 5

        try:
            msg = await bot.wait_for("message", check=check, timeout=30.0)
        except asyncio.TimeoutError:
            return await interaction.followup.send("⏰ Zaman aşımı.", ephemeral=True)

        tc = msg.content.strip()
        await msg.delete()

        bekleme = await interaction.followup.send(f"⏳ `{tc}` sorgulanıyor...")

        async with sorgu_lock:
            try:
                page = await _ensure_browser()
                kayitlar, vesika, ip, mesaj = await _hizli_sorgu(page, url_slug, tc)

                if not kayitlar and not vesika:
                    icerik = f"ℹ️ `{tc}` için kayıt bulunamadı."
                    if mesaj:
                        icerik += f"\n```{mesaj[:180]}```"
                    return await bekleme.edit(content=icerik)

                embed = discord.Embed(
                    title=f"📋 {label} Sonucu",
                    description=f"**Sorgu:** `{tc}`",
                    color=discord.Color.blue(),
                )

                if kayitlar:
                    for i, vals in enumerate(kayitlar[:5]):
                        if len(vals) >= 2:
                            icerik = " | ".join(vals[:4])
                            embed.add_field(name=f"Kayıt {i+1}", value=icerik[:1024], inline=False)
                        elif len(vals) == 1:
                            embed.add_field(name=f"Kayıt {i+1}", value=vals[0][:1024], inline=False)

                files = []
                if vesika:
                    header, b64 = vesika.split(",", 1)
                    files.append(discord.File(io.BytesIO(base64.b64decode(b64)), filename=f"{tc}.jpg"))
                    embed.set_image(url=f"attachment://{tc}.jpg")

                embed.set_footer(text=f"Sorgulayan: {interaction.user} | IP: {ip or 'Bilinmiyor'}")
                try:
                    await bekleme.delete()
                except Exception:
                    pass

                if files:
                    await interaction.followup.send(embed=embed, files=files)
                else:
                    await interaction.followup.send(embed=embed)

            except Exception as e:
                print("DEBUG: EXCEPTION:\n" + traceback.format_exc())
                await bekleme.edit(content=f"❌ Hata: {type(e).__name__}: {e}")


class MenuView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(MenuSelect())


@bot.command(name="menu")
@commands.guild_only()
async def menu_cmd(ctx):
    member = ctx.author if isinstance(ctx.author, discord.Member) else ctx.guild.get_member(ctx.author.id)
    if not _has_role(member):
        return await ctx.send("❌ Yetkiniz yok.")

    embed = discord.Embed(
        title="📊 VIP Sorgulama Menüsü",
        description="Aşağıdaki menüden bir sorgulama türü seçin. Tarayıcı arka planda açık kaldığı için sorgular hızlıdır.",
        color=discord.Color.blurple()
    )
    await ctx.send(embed=embed, view=MenuView())


if __name__ == "__main__":
    print("DEBUG: Bot başlatılıyor...")
    bot.run(TOKEN)
