import os
import time
import base64
import io
import threading
import discord
from discord.ext import commands
import aiohttp
from flask import Flask, request, jsonify, send_from_directory
from playwright.sync_api import sync_playwright

# --- AYARLAR ---
TOKEN = os.getenv("DISCORD_TOKEN")  # Render'da environment variable olarak tanımla
YETKILI_ROL_ID = 1581564306204397749
API_KEY = "okul-muduru-ozel-sifre-123"
PANEL_EMAIL = "envals@gmail.com"
PANEL_PASSWORD = "envals123"

# Taze Cookie'ler (Giriş patlarsa yedek)
COOKIES = [
    {"name": "PHPSESSID", "value": "J-t6B%2CjSs9Ec5rGs0L3yTU-UsW43tSq4", "domain": ".panelabi-52345.top", "path": "/"},
    {"name": "cf_clearance", "value": "CtSsJa8lJrKeGKP1N5Lyh6ZoWdqJQglYNdwUm0mg4is-fdWPSy0UUDKtZuKHTt7i4R0DG_hcQBnzuBlMFviPaNeQqKlz899r009aK8E1C3Oa2j4bFPtSnWuqpAo2v7T79EcQufWWykGlZjfWZh7fQe-SuzJl4D2_uoqSK6Nkt5cLr3CzbbHb5ikhOcslRP-6YdZ8gzPVuY9n5Ey9LMjXw8mxSC-h718WcSKCATCaJ1chOf9qQCuPiaGAvXjhwv1Gd-HcAFRgtXLCU3wguA9CBX1ox8qPcAJokgNA_ohEDgTykg-dKtCsW4doqwHCtoJYWubX3MEvhvNGauHqzaEaEaJFFJplg7mpJkEmI0RJkDY6E46XSZWsD1XVubx6eotv_QhtzeZIIiPBGK4N2P9R2ZN7Cs6qQl3XzGlg3hIU2_1z7WFlJH4Q_2g_OJHEknkKUqKrIa732km29VbYef0MslkyBgIy8EQozTsWLwFHNkbPxdytvdFsUvn2DjZmKPJS9yV5YV5DGaG94JbErePP2a0JW1Hd1nRAnQSXIcJvQqwtj2GFt6t7KK46YWzSxHvjZ1dWuFGmdT23UOWFcw5HTUZ3C-g9QJnq4G5eGfLxohzrK3OaGkZqSeFpFYhzfVxe0Lhrj40WmYahSsUu0XG2Tfc9INXnrCpsp3RWmQMOiMu6yoW5c4Ar3-DTipj9QCmnOKbOjWwHXm3brjAgtBhK0cLkxbrDQC9UZ7d9DXqbgO5LlXJHLnQw4A5roL1Lx1-yypth9rn1-guwU0kfgcAeCUMYusPlB7roHKRExObGjTb9XNGCSrdRqhg1DLK9DDBH-dgIh1868NxN2aongtM3q8TU6SOX8RH_GT0QrJI0KbMS_4GHsI9M6tAJibjQUu_wHCnsVuNrUpVdY1bqZs0o1K-mCDX1gjgcssvHhFNXbDMcZI32nqENOt-QAtLDBDLefdcShnWKMANe0rGJe8FGtnwHW3RHD8WtNwIn4z2ACaYmPsA0jrHWFditZKC1N3HpB-cvOdY43d1S-WSdpvaZHHMpS6ut_3JkffBWKMssFbuXBLu_licVZDcXvdsHzrlV67uDT1xrM5_vlLSl", "domain": ".panelabi-52345.top", "path": "/"},
]

# ==========================================
# 1. KISIM: PLAYWRIGHT VE FLASK API (Arka Plan)
# ==========================================
app = Flask(__name__)
BASE = "https://panelabi-52345.top"
SORGU_URL = f"{BASE}/lisevesikasorgu"
OUT_DIR = "vesikalar"
os.makedirs(OUT_DIR, exist_ok=True)

FLASK_PORT = int(os.getenv("PORT", "8000"))
FLASK_URL = f"http://127.0.0.1:{FLASK_PORT}"

def sorgula_ve_kaydet(tc):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Linux; Android 16; Pixel 10) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36",
            viewport={"width": 1280, "height": 900}, locale="tr-TR"
        )
        context.add_cookies(COOKIES)
        page = context.new_page()

        try:
            page.goto(SORGU_URL, wait_until="domcontentloaded", timeout=45000)

            # Giriş ekranı kontrolü
            if "Giriş Yap" in page.title() or page.locator('input[type="password"]').count() > 0:
                print("DEBUG: Giriş ekranı algılandı. Otomatik giriş yapılıyor...")

                email_input = page.locator('input[type="email"], input[name="email"], input[name="username"], input[placeholder*="e-posta"], input[placeholder*="Kullanıcı"]').first
                email_input.fill(PANEL_EMAIL)

                pass_input = page.locator('input[type="password"]').first
                pass_input.fill(PANEL_PASSWORD)

                login_btn = page.locator('button[type="submit"], button:has-text("Giriş Yap")').first
                login_btn.click()
                time.sleep(5)
                page.goto(SORGU_URL, wait_until="domcontentloaded", timeout=45000)

            print("DEBUG: TC kutusu aranıyor...")
            tc_input = page.locator('input[name="txttc"]')
            tc_input.wait_for(state="visible", timeout=10000)
            tc_input.fill(tc)
            time.sleep(0.5)

            submit_btn = page.locator('button[type="submit"], button:has-text("Sorgula")').first
            submit_btn.click()
            time.sleep(5)

            vesika_path = None
            img_srcs = page.eval_on_selector_all("img", "els => els.map(e => e.src)")
            for src in img_srcs:
                if src and src.startswith("data:image"):
                    header, b64 = src.split(",", 1)
                    ext = "jpg" if "jpeg" in header else "png"
                    vesika_path = os.path.join(OUT_DIR, f"{tc}.{ext}")
                    with open(vesika_path, "wb") as f:
                        f.write(base64.b64decode(b64))
                    break

            kayitlar = []
            rows = page.query_selector_all("table tbody tr")
            if rows:
                for tr in rows:
                    cells = tr.query_selector_all("td")
                    if len(cells) >= 11:
                        vals = [c.inner_text().strip() for c in cells]
                        kayitlar.append({
                            "tc": vals[0], "ad_soyad": vals[1], "cinsiyet": vals[2],
                            "dogum_tarihi": vals[3], "dogum_yeri": vals[4], "anne_adi": vals[5],
                            "baba_adi": vals[6], "okul": vals[7], "sinif": vals[8],
                            "no": vals[9], "basari_puani": vals[10], "obp": vals[11] if len(vals) > 11 else "",
                        })
            return {"vesika": vesika_path, "kayitlar": kayitlar}
        except Exception as e:
            page.screenshot(path="hata.png")
            raise e
        finally:
            context.close()
            browser.close()

@app.route("/vesikalar/<path:fname>")
def vesika(fname):
    return send_from_directory(OUT_DIR, fname)

@app.route("/api/sorgu")
def api_sorgu():
    if request.headers.get("X-API-KEY") != API_KEY:
        return jsonify({"ok": False, "err": "Yetkisiz"}), 401
    tc = request.args.get("tc", "").strip()
    if not tc or len(tc) != 11 or not tc.isdigit():
        return jsonify({"ok": False, "err": "Geçersiz TC"}), 400
    try:
        res = sorgula_ve_kaydet(tc)
        img_url = f"/vesikalar/{os.path.basename(res['vesika'])}" if res["vesika"] else None
        if not img_url and not res["kayitlar"]:
            return jsonify({"ok": False, "err": "Kayıt yok"}), 404
        host = request.host_url.rstrip('/')
        return jsonify({"ok": True, "tc": tc, "vesika": f"{host}{img_url}" if img_url else None, "kayitlar": res["kayitlar"]})
    except Exception as e:
        return jsonify({"ok": False, "err": str(e)}), 500

def run_flask():
    app.run(host="0.0.0.0", port=FLASK_PORT, debug=False, threaded=True, use_reloader=False)

# ==========================================
# 2. KISIM: DISCORD BOTU (Ön Yüz)
# ==========================================
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f'{bot.user} olarak Discord\'a bağlandı!')

@bot.command(name="sorgula")
async def sorgula(ctx, tc: str):
    if not any(role.id == YETKILI_ROL_ID for role in ctx.author.roles):
        await ctx.send("❌ Yetkiniz yok.")
        return
    if not tc.isdigit() or len(tc) != 11:
        await ctx.send("❌ 11 haneli TC girin.")
        return

    mesaj = await ctx.send(f"⏳ `{tc}` sorgulanıyor, bekleyin...")
    headers = {"X-API-KEY": API_KEY}

    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(f"{FLASK_URL}/api/sorgu?tc={tc}", headers=headers, timeout=120) as response:
                if response.status == 200:
                    data = await response.json()
                    if not data.get("ok"):
                        await mesaj.edit(content=f"❌ Hata: {data.get('err')}")
                        return

                    embed = discord.Embed(title=f"📋 Sorgu Sonucu", description=f"**TC:** {tc}", color=discord.Color.blue())
                    kayitlar = data.get("kayitlar", [])
                    if kayitlar:
                        k = kayitlar[0]
                        embed.add_field(name="Ad Soyad", value=k.get('ad_soyad', '-'), inline=True)
                        embed.add_field(name="Cinsiyet", value=k.get('cinsiyet', '-'), inline=True)
                        embed.add_field(name="Doğum Tarihi", value=k.get('dogum_tarihi', '-'), inline=True)
                        embed.add_field(name="Doğum Yeri", value=k.get('dogum_yeri', '-'), inline=True)
                        embed.add_field(name="Anne Adı", value=k.get('anne_adi', '-'), inline=True)
                        embed.add_field(name="Baba Adı", value=k.get('baba_adi', '-'), inline=True)
                        embed.add_field(name="Okul", value=k.get('okul', '-'), inline=False)
                        embed.add_field(name="Sınıf / No", value=f"{k.get('sinif', '-')} / {k.get('no', '-')}", inline=True)
                        embed.add_field(name="Başarı Puanı", value=k.get('basari_puani', '-'), inline=True)

                    files = []
                    vesika_url = data.get("vesika")
                    if vesika_url:
                        async with session.get(vesika_url) as img_resp:
                            if img_resp.status == 200:
                                img_data = await img_resp.read()
                                files.append(discord.File(io.BytesIO(img_data), filename=f"{tc}.jpg"))
                                embed.set_thumbnail(url=f"attachment://{tc}.jpg")

                    await mesaj.edit(content="✅ Sorgu tamamlandı!", embed=embed, attachments=files)
                else:
                    await mesaj.edit(content=f"❌ API Hatası: {response.status}")
        except Exception as e:
            await mesaj.edit(content=f"❌ Bağlantı hatası: {str(e)}")

if __name__ == "__main__":
    # Flask'ı arka planda başlat (API için)
    threading.Thread(target=run_flask, daemon=True).start()
    print(f"API arka planda başlatıldı (Port {FLASK_PORT})")

    # Discord botunu başlat
    bot.run(TOKEN)
