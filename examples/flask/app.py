"""obrix-serve Flask örneği.

Çalıştırmak için:
    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    obrix ekle examples/flask
    obrix baslat flask-ornek
"""
from datetime import datetime

from flask import Flask, jsonify, render_template_string

app = Flask(__name__)

SAYFA = """<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Flask örneği</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0e1116;
color:#d7dee7;font:16px/1.6 system-ui,sans-serif}main{max-width:36rem;padding:2rem}
h1{font-size:1.5rem;margin:0 0 .5rem}code{background:#161b22;border:1px solid #26303b;
border-radius:6px;padding:.05rem .35rem}.saat{color:#58a6ff}</style></head><body><main>
<h1>Flask çalışıyor</h1>
<p>Sunucu saati: <span class="saat">{{ saat }}</span></p>
<p>JSON uç noktası: <code>/api</code> · health: <code>/saglik</code></p>
</main></body></html>"""


@app.route("/")
def ana():
    return render_template_string(SAYFA, saat=datetime.now().strftime("%d.%m.%Y %H:%M:%S"))


@app.route("/api")
def api():
    return jsonify({"durum": "tamam", "zaman": datetime.now().isoformat(timespec="seconds")})


@app.route("/saglik")
def saglik():
    return "ok"


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
