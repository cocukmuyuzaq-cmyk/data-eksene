import os
import time
import base64
from playwright.sync_api import sync_playwright

BASE = "https://panelabi-52345.top"
SORGU_URL = f"{BASE}/lisevesikasorgu"

COOKIES = [
    {"name": "PHPSESSID", "value": "GdlRfM19xYTOy3IvMze0%2C2gsRvXz9vej", "domain": ".panelabi-52345.top", "path": "/"},
    {"name": "cf_clearance", "value": "ClfdAz8NHf1KUAzREsgs4PabcGJtwtwi_VT9ZKp6v-ZfGgjM_ePE0id1MMq27QZH7arjLITBcF9yjMlD71IOzdlpBPTldShojeOlgDG9JMi-IolnLUeX26lXCk_M4ThcR66fvvBcCf6fSt_DPyql_dRs7xOeh9CXHiPyPihAw1X86vVsFSRvVOwCh41XwIyVOzVl3U2k1QguB7J0rG10WmMItHS_i0hcGIe0B08v5nOqMyWfOOiqrYxJTpsfLas1S2I4708d8VsWrUi6jLWctOSlyvD2PdJq1ArSCvXf0bwa7uLED_lFFllNuoNH0LEUBkOT2411GToaTrksvAgWgIIxjfl2V7lxozma5On1Y-FUAlY7o3vLR6jvg4g4GMTz6fI2l7K-KjlaQ_xfUU-LRSSFBk5X3-b_9k7199jBq0WDo7gu3XVGJ1K07qNWLBhCLw5hKOoEO3-n5_Ky9EE_G6ghAie2XNS_5Dco6ZFVvuNVmPTOx2PGO2aGiObFLqar7-89yav_1q7sYkypghEqrcBhsC2GeBRoYANoN53Q-iqA2OyV2_WlcdkjC5Ac8MNxCtGzVQIFpdhmH-0emXidSJSuJNHjYHGqplZwWUtf76VWZXw1vvTQz9mL9Vuehkig2GYBxOT7iCVSqfwBggbyeQ8JOz-Snbd79Nch0I8xha0KMvB1MgJobF3Jm4JizXFZNcX6esbNb6cgf9jlrpeGkU9m5jvgO8c4gBXCyBamTciiYkqImcWomJ-U6m85c5TToc4_ImUYxl2_S7daCB0dmC12Njng5o9ePvMa7vAFitE-lOxA3m2MP9qwP6LWCM4Vy26Y_CpDnCZm6tflY5DFm-NMSJQVWSKFIkRLIiGfLen16IIy1FbUlZxZUzh3BwMRBUtEECm9w06ZrB3qmIrS-uTRJSjXiXcL8y2a4faa49C9AT9p0NePhYY_t-mfxmvp2o5ZCAtkeasb6Iw8Q-_bV2LSvs9NP1pYziHrebpGn8P5jsLpDwYtiH_isLItkiGZm49MBRDVpHgBgypEBWF4zjoU-8CWx0GVhjAPhCr10AR7Rgkxe88ub31vD6TwkQLMqFOujQ", "domain": ".panelabi-52345.top", "path": "/"},
]

OUT_DIR = os.environ.get("VESIKA_DIR", "vesikalar")
os.makedirs(OUT_DIR, exist_ok=True)


def _tablo_bul(page):
    rows = page.query_selector_all("table tbody tr")
    if not rows:
        return []
    kayitlar = []
    for tr in rows:
        cells = tr.query_selector_all("td")
        if len(cells) < 11:
            continue
        vals = [c.inner_text().strip() for c in cells]
        kayit = {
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
        }
        if kayit["tc"]:
            kayitlar.append(kayit)
    return kayitlar


def sorgula_ve_kaydet(tc: str, pw):
    browser = pw.chromium.launch(
        headless=True,
        args=[
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-gpu",
            "--single-process",
            "--no-zygote",
            "--disable-setuid-sandbox",
            "--disable-accelerated-2d-canvas",
            "--disable-software-rasterizer",
            "--js-flags=--max-old-space-size=128",
        ]
    )
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Linux; Android 16; Pixel 10) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36",
        viewport={"width": 1280, "height": 900},
        locale="tr-TR",
    )
    context.add_cookies(COOKIES)
    page = context.new_page()

    try:
        page.goto(SORGU_URL, wait_until="domcontentloaded", timeout=45000)
        if "challenge" in page.url.lower() or "Just a moment" in page.title():
            raise RuntimeError("Cloudflare bloğu. Cookie'ler süresi dolmuş.")

        tc_input = page.locator('input[placeholder*="11 haneli"], input[placeholder*="TC Kimlik"]').first
        tc_input.fill(tc)
        page.locator('button:has-text("Sorgula"), button:has-text("SORGULA")').first.click()
        time.sleep(3)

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
        if not vesika_path:
            for src in img_srcs:
                if not src or "logo" in src.lower() or "avatar" in src.lower():
                    continue
                try:
                    resp = context.request.get(src)
                    if resp.ok and len(resp.body()) > 2000:
                        vesika_path = os.path.join(OUT_DIR, f"{tc}.jpg")
                        with open(vesika_path, "wb") as f:
                            f.write(resp.body())
                        break
                except Exception:
                    continue

        kayitlar = _tablo_bul(page)
        return {"vesika": vesika_path, "kayitlar": kayitlar}

    finally:
        context.close()
        browser.close()
