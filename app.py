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

        return jsonify({
            "ok": True,
            "tc": tc,
            "vesika": img_url,
            "kayitlar": res["kayitlar"],
        })
    except Exception as e:
        return jsonify({"ok": False, "err": str(e)}), 500


@app.route("/health")
def health():
    return jsonify({"ok": True})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
