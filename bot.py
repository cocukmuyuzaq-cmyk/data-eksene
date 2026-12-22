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
        print("DEBUG: Email yazıldı")

        pw_inp = page.locator(
            'input[name="password"], input[type="password"], input[placeholder*="şifre"], input[placeholder*="Şifre"]'
        ).first
        await pw_inp.wait_for(state="visible", timeout=10000)
        await pw_inp.fill(PANEL_PASSWORD)
        print("DEBUG: Şifre yazıldı")

        btn = page.locator(
            'button[type="submit"], input[type="submit"], button:has-text("Giriş"), button:has-text("Login"), button:has-text("GİRİŞ")'
        ).first
        if await btn.count() > 0:
            await btn.click()
            print("DEBUG: Login butonuna tıklandı")
        else:
            await pw_inp.press("Enter")
            print("DEBUG: Login için Enter gönderildi")

        # Yönlendirmenin tamamen bitmesini bekle
        try:
            await page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            try:
                await page.wait_for_load_state("domcontentloaded", timeout=15000)
            except Exception:
                pass
        await asyncio.sleep(2)
        print(f"DEBUG: Login sonrası URL: {page.url}")
        return True
    except Exception as e:
        print(f"DEBUG: Login sırasında hata: {e}")
        return False


async def _git(page, url):
    """Güvenli goto: navigasyon çakışması olursa tekrar dener."""
    for i in range(3):
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            return
        except Exception as e:
            print(f"DEBUG: goto deneme {i+1} hata: {e}")
            await asyncio.sleep(1.5)
    raise RuntimeError(f"Sayfaya gidilemedi: {url}")


async def _tek_deneme(tc, page):
    print(f"DEBUG: _tek_deneme -> tc={tc}")
    inp = page.locator('input[name="txttc"], #tc').first
    await inp.wait_for(state="visible", timeout=15000)
    await inp.fill(tc)
    await inp.dispatch_event("input")
    await inp.dispatch_event("change")
    print(f"DEBUG: TC yazıldı: {tc}")

    btn = page.locator("#submitSearchText")
    if await btn.count() > 0:
        await btn.first.click()
        print("DEBUG: #submitSearchText tıklandı")
    else:
        btn2 = page.locator('button:has-text("Sorgula"), span:has-text("Sorgula")')
        if await btn2.count() > 0:
            await btn2.first.click()
            print("DEBUG: Sorgula butonu tıklandı")
        else:
            await inp.press("Enter")
            print("DEBUG: Enter gönderildi")

    try:
        await page.wait_for_load_state("domcontentloaded", timeout=20000)
    except Exception as e:
        print(f"DEBUG: domcontentloaded uyarı: {e}")
    try:
        await page.wait_for_selector("table tbody tr, img[src^='data:image']", timeout=20000)
    except Exception as e:
        print(f"DEBUG: selector uyarı: {e}")

    kayitlar = []
    rows = await page.query_selector_all("table tbody tr")
    print(f"DEBUG: Satır sayısı: {len(rows)}")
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
            print(f"DEBUG: Vesika bulundu (uzunluk={len(src)})")
            break

    ip = await _ip_bul(page)
    print(f"DEBUG: Sorgu sonrası IP: {ip}")
    return kayitlar, vesika, ip


async def sorgula_pw(tc, deneme=2):
    print(f"DEBUG: sorgula_pw başladı -> tc={tc}")
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=HEADLESS,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
            ],
        )
        print(f"DEBUG: Chromium açıldı (headless={HEADLESS})")

        context = await browser.new_context(
            locale="tr-TR",
            viewport={"width": 1280, "height": 900},
        )
        page = await context.new_page()
        await _git(page, PANEL_URL)
        print(f"DEBUG: Aktif URL: {page.url}")

        await _login_yap(page)

        # Login sonrası yönlendirme bitmiş olmalı, panele git
        if "lisevesikasorgu" not in (page.url or ""):
            print("DEBUG: Login sonrası panele gidiliyor")
            await _git(page, PANEL_URL)

        print(f"DEBUG: Sorgu öncesi URL: {page.url}")

        son_hata = None
        for i in range(1, deneme + 1):
            try:
                print(f"DEBUG: === DENEME {i}/{deneme} ===")
                sonuc = await _tek_deneme(tc, page)
                await browser.close()
                return sonuc
            except Exception as e:
                son_hata = e
                print(f"DEBUG: Deneme {i} hata: {type(e).__name__}: {e}")
                print(traceback.format_exc())
                if i < deneme:
                    await asyncio.sleep(1.5)
        await browser.close()
        raise son_hata


@bot.command(name="sorgula")
@commands.guild_only()
async def sorgula_cmd(ctx, tc: str = None):
    print(f"DEBUG: !sorgula -> {ctx.author} tc={tc}")
    member = ctx.author if isinstance(ctx.author, discord.Member) else ctx.guild.get_member(ctx.author.id)
    if not _has_role(member):
        await ctx.send("❌ Yetkiniz yok.")
        return
    if not tc or not tc.isdigit() or len(tc) != 11:
        await ctx.send("❌ 11 haneli TC girin.")
        return

    async with sorgu_lock:
        bekleme = await ctx.send(f"⏳ `{tc}` sorgulanıyor...")
        try:
            kayitlar, vesika, ip = await sorgula_pw(tc)

            if not kayitlar and not vesika:
                await bekleme.edit(content=f"ℹ️ `{tc}` için kayıt bulunamadı.")
                return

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

            embed.set_footer(text=f"Sorgulayan: {ctx.author}")

            try:
                await bekleme.delete()
            except Exception as e:
                print(f"DEBUG: bekleme mesajı silinemedi: {e}")

            if files:
                await ctx.send(embed=embed, files=files)
            else:
                await ctx.send(embed=embed)

            print(f"DEBUG: ✅ Sorgu tamamlandı | TC={tc} | IP={ip}")

        except Exception as e:
            tam = traceback.format_exc()
            print("DEBUG: EXCEPTION:\n" + tam)
            try:
                await bekleme.edit(content=f"❌ Hata: {type(e).__name__}: {e}")
            except Exception as se:
                print(f"DEBUG: hata mesajı gönderilemedi: {se}")


if __name__ == "__main__":
    print("DEBUG: Bot başlatılıyor...")
    bot.run(TOKEN)
