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
PANEL_URL = "https://panelabi-52345.top/lisevesikasorgu"

PANEL_EMAIL = "bright-wolf298@lumenbay.info"
PANEL_PASSWORD = "yunaisbest"

HEADLESS = True

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)

sorgu_lock = asyncio.Lock()

MENU_ITEMS = [
    ("TC Sorgulama (Lise Vesika)", "vesika_sorgu", "Kimlik ve okul bilgisi sorgula"),
    ("Ad Soyad Sorgusu", "ad_soyad", "İsimden kişi bul"),
    ("TC > GSM", "tc_to_gsm", "TC'den telefon numarası bul"),
    ("GSM > TC", "gsm_to_tc", "Telefondan TC bul"),
    ("Adres Sorgulama", "adres", "Güncel adres sorgula"),
    ("Hane Sorgulama", "hane", "Hane bilgisi getir"),
    ("Bina Sorgulama", "bina", "Bina kaydı getir"),
    ("Köy Sorgulama", "koy", "Köy kaydı getir"),
    ("Plaka Sorgu", "plaka", "Araç plakası sorgula"),
    ("Aile Sorgu", "aile", "Aile kaydını getir"),
    ("Evlilik Sorgulama", "evlilik", "Evlilik kaydı sorgula"),
    ("Anne Tarafı Sorgulama", "anne_tarafi", "Anne tarafından akrabalar"),
    ("Baba Tarafı Sorgulama", "baba_tarafi", "Baba tarafından akrabalar"),
    ("Tapu Sorgu", "tapu", "Tapu kaydı sorgula"),
    ("Şirket Sorgu", "sirket", "Şirket bilgisi getir"),
    ("Meslek Sorgu", "meslek", "Meslek bilgisi getir"),
    ("Yaş Sorgulama", "yas", "Doğum tarihinden yaş hesapla"),
]

@bot.event
async def on_ready():
    print(f"DEBUG: {bot.user} olarak Discord'a bağlandı! (ID: {bot.user.id})")


def _has_role(member):
    return member and any(r.id == YETKILI_ROL_ID for r in getattr(member, "roles", []))


async def _ip_bul(page):
    try:
        ip = await page.evaluate("""async () => {
            try {
                const r = await fetch('https://api.ipify.org?format=json');
                const j = await r.json();
                return j.ip;
            } catch (e) { return null; }
        }""")
        return ip
    except Exception as e:
        print(f"DEBUG: IP alma hatası: {e}")
        return None


async def _login_yap(page):
    print("DEBUG: Login kontrol ediliyor...")
    try:
        email_inp = page.locator(
            'input[name="email"], input[type="email"], input[name="username"], input[placeholder*="mail"], input[placeholder*="E-posta"]'
        ).first
        if await email_inp.count() == 0:
            print("DEBUG: Login formu yok, zaten giriş yapılmış olabilir")
            return False

        await email_inp.wait_for(state="visible", timeout=10000)
        await email_inp.fill(PANEL_EMAIL)

        pw_inp = page.locator(
            'input[name="password"], input[type="password"], input[placeholder*="şifre"], input[placeholder*="Şifre"]'
        ).first
        await pw_inp.wait_for(state="visible", timeout=10000)
        await pw_inp.fill(PANEL_PASSWORD)

        btn = page.locator(
            'button[type="submit"], input[type="submit"], button:has-text("Giriş"), button:has-text("Login"), button:has-text("GİRİŞ")'
        ).first
        if await btn.count() > 0:
            await btn.click()
        else:
            await pw_inp.press("Enter")

        try:
            await page.wait_for_load_state("domcontentloaded", timeout=20000)
        except Exception:
            pass
        await asyncio.sleep(2)
        print(f"DEBUG: Login sonrası URL: {page.url}")
        return True
    except Exception as e:
        print(f"DEBUG: Login sırasında hata: {e}")
        return False


async def _tek_deneme(tc, page):
    print(f"DEBUG: _tek_deneme -> tc={tc}")
    inp = page.locator('input[name="txttc"], #tc').first
    await inp.wait_for(state="visible", timeout=15000)
    await inp.fill(tc)
    await inp.dispatch_event("input")
    await inp.dispatch_event("change")

    btn = page.locator("#submitSearchText")
    if await btn.count() > 0:
        await btn.first.click()
    else:
        btn2 = page.locator('button:has-text("Sorgula"), span:has-text("Sorgula")')
        if await btn2.count() > 0:
            await btn2.first.click()
        else:
            await inp.press("Enter")

    try:
        await page.wait_for_load_state("domcontentloaded", timeout=20000)
    except Exception:
        pass
    try:
        await page.wait_for_selector("table tbody tr, img[src^='data:image']", timeout=20000)
    except Exception:
        pass

    kayitlar = []
    rows = await page.query_selector_all("table tbody tr")
    for tr in rows:
        cells = await tr.query_selector_all("td")
        if len(cells) >= 11:
            vals = [(await c.inner_text()).strip() for c in cells]
            kayitlar.append({
                "tc": vals[0],
                "ad_soyad": vals[1],
                "cinsiyet": vals[2],
                "dogum_tarihi": vals[3],
                "dogum_yeri": vals[4],
                "anne_adi": vals[5],
                "baba_adi": vals[6],
                "okul": vals[7],
                "sinif": vals[8],
                "no": vals[9],
                "basari_puani": vals[10],
                "obp": vals[11] if len(vals) > 11 else "",
            })

    vesika = None
    imgs = await page.eval_on_selector_all("img", "els => els.map(e => e.src)")
    for src in imgs:
        if src and src.startswith("data:image"):
            vesika = src
            break

    ip = await _ip_bul(page)
    return kayitlar, vesika, ip


async def sorgula_pw(tc, deneme=2):
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=HEADLESS,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        )
        context = await browser.new_context(locale="tr-TR", viewport={"width": 1280, "height": 900})
        page = await context.new_page()
        await page.goto(PANEL_URL, wait_until="domcontentloaded", timeout=45000)
        await _login_yap(page)

        if "lisevesikasorgu" not in (page.url or ""):
            await page.goto(PANEL_URL, wait_until="domcontentloaded", timeout=45000)

        son_hata = None
        for i in range(1, deneme + 1):
            try:
                sonuc = await _tek_deneme(tc, page)
                await browser.close()
                return sonuc
            except Exception as e:
                son_hata = e
                print(f"DEBUG: Deneme {i} hata: {e}")
                if i < deneme:
                    await asyncio.sleep(1.5)
        await browser.close()
        raise son_hata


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

        secim = self.values[0]

        if secim != "vesika_sorgu":
            return await interaction.response.send_message(f"⚠️ **{secim}** modülü henüz aktif değil (yapım aşamasında).", ephemeral=True)

        await interaction.response.send_message("🔢 Lütfen 11 haneli TC numarasını girin:", ephemeral=True)

        def check(m):
            return m.author.id == interaction.user.id and m.channel.id == interaction.channel.id and m.content.isdigit() and len(m.content) == 11

        try:
            msg = await bot.wait_for("message", check=check, timeout=30.0)
        except asyncio.TimeoutError:
            return await interaction.followup.send("⏰ Zaman aşımı. İşlem iptal edildi.", ephemeral=True)

        tc = msg.content
        await msg.delete()

        bekleme = await interaction.followup.send(f"⏳ `{tc}` sorgulanıyor...")

        async with sorgu_lock:
            try:
                kayitlar, vesika, ip = await sorgula_pw(tc)

                if not kayitlar and not vesika:
                    return await bekleme.edit(content=f"ℹ️ `{tc}` için kayıt bulunamadı.")

                embed = discord.Embed(
                    title="📋 Sorgu Sonucu",
                    description=f"**TC:** `{tc}`",
                    color=discord.Color.blue(),
                )
                if kayitlar:
                    k = kayitlar[0]
                    embed.add_field(name="Ad Soyad", value=k["ad_soyad"] or "-", inline=True)
                    embed.add_field(name="Cinsiyet", value=k["cinsiyet"] or "-", inline=True)
                    embed.add_field(name="Doğum Tarihi", value=k["dogum_tarihi"] or "-", inline=True)
                    embed.add_field(name="Doğum Yeri", value=k["dogum_yeri"] or "-", inline=True)
                    embed.add_field(name="Anne Adı", value=k["anne_adi"] or "-", inline=True)
                    embed.add_field(name="Baba Adı", value=k["baba_adi"] or "-", inline=True)
                    embed.add_field(name="Okul", value=k["okul"] or "-", inline=False)
                    embed.add_field(name="Sınıf / No", value=f"{k['sinif'] or '-'} / {k['no'] or '-'}", inline=True)
                    embed.add_field(name="Başarı Puanı", value=k["basari_puani"] or "-", inline=True)
                    embed.add_field(name="OBP", value=k["obp"] or "-", inline=True)

                files = []
                if vesika:
                    header, b64 = vesika.split(",", 1)
                    files.append(discord.File(io.BytesIO(base64.b64decode(b64)), filename=f"{tc}.jpg"))
                    embed.set_image(url=f"attachment://{tc}.jpg")

                embed.set_footer(text=f"Sorgulayan: {interaction.user}")
                try:
                    await bekleme.delete()
                except:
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
        description="Aşağıdaki menüden bir sorgulama türü seçin.",
        color=discord.Color.blurple()
    )
    await ctx.send(embed=embed, view=MenuView())


if __name__ == "__main__":
    print("DEBUG: Bot başlatılıyor...")
    bot.run(TOKEN)
