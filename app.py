from flask import Flask, request, jsonify, send_from_directory
import os
from playwright.sync_api import sync_playwright
from vesika_sorgu import sorgula_ve_kaydet, OUT_DIR

app = Flask(__name__, static_folder=None)
_pw = None


def get_pw():
    global _pw
    if _pw is None:
        _pw = sync_playwright().start()
    return _pw


@app.route("/")
def home():
    return """<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><title>Vesika Sorgu</title>
<style>body{font-family:system-ui,sans-serif;background:#0a0c10;color:#e5e7eb;padding:40px;max-width:600px;margin:0 auto}
input,button{padding:10px 14px;font-size:16px;border-radius:8px;border:1px solid #333;background:#111;color:#fff}
button{background:#2563eb;cursor:pointer}pre{background:#111;padding:16px;border-radius:12px;overflow:auto}img{max-width:200px;border-radius:12px;margin-top:16px}</style></head>
<body><h2>Vesika Sorgu</h2>
<input id="tc" maxlength="11" placeholder="11 haneli TC"><button onclick="go()">Sorgula</button>
<div id="out"></div>
<script>
async function go(){const tc=document.getElementById('tc').value.trim();const out=document.getElementById('out');out.innerHTML='yükleniyor...';
try{const r=await fetch('/api/sorgu?tc='+tc);const d=await r.json();
if(d.ok){out.innerHTML=(d.vesika?'<img src="'+d.vesika+'">':'')+'<pre>'+JSON.stringify(d.kayitlar,null,2)+'</pre>';}
else{out.textContent=d.err||'hata';}}catch(e){out.textContent='hata: '+e.message;}}
</script></body></html>"""


@app.route("/vesikalar/<path:fname>")
def vesika(fname):
    return send_from_directory(OUT_DIR, fname)


@app.route("/api/sorgu", methods=["GET", "POST"])
def api_sorgu():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        tc = str(data.get("tc", "")).strip()
    else:
        tc = request.args.get("tc", "").strip()

    if not tc or not tc.isdigit() or len(tc) != 11:
        return jsonify({"ok": False, "err": "geçerli 11 haneli TC gir"}), 400

    try:
        pw = get_pw()
        res = sorgula_ve_kaydet(tc, pw)
        img_url = f"/vesikalar/{os.path.basename(res['vesika'])}" if res["vesika"] else None

        if not img_url and not res["kayitlar"]:
            return jsonify({"ok": False, "err": "kayıt bulunamadı"}), 404

        return jsonify({"ok": True, "tc": tc, "vesika": img_url, "kayitlar": res["kayitlar"]})
    except Exception as e:
        return jsonify({"ok": False, "err": str(e)}), 500


@app.route("/health")
def health():
    return jsonify({"ok": True})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port, debug=False)
