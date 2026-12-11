"""Tarayıcı panosu: siteleri gör, başlat/durdur, Tor durumunu izle."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import tor, util

VARSAYILAN_PORT = 8383


# ---------------------------------------------------------------- süreç
def _pid_path() -> Path:
    return util.pids_dir() / "panel.json"


def pid() -> int | None:
    try:
        return int(util.read_json(_pid_path(), {}).get("pid", 0)) or None
    except (TypeError, ValueError):
        return None


def running() -> bool:
    p = pid()
    if not p or not util.pid_alive(p):
        return False
    env = util.pid_env(p)
    if env and b"OBRIX_SERVE_PANEL=1" not in env.split(b"\0"):
        return False
    return True


def port() -> int:
    st = util.read_json(_pid_path(), {})
    return int(st.get("port") or VARSAYILAN_PORT)


def start(port: int = VARSAYILAN_PORT, lan: bool = False, token: str | None = None) -> dict:
    if running():
        return {"running": True, "port": port(), "already": True}
    if not util.port_free(port, "0.0.0.0" if lan else "127.0.0.1"):
        port = util.free_port(None)
    token = (token or secrets.token_urlsafe(12)) if lan else None
    cmd = [sys.executable, "-m", "obrixserve.panel", "--serve",
           "--port", str(port)]
    if token:
        cmd += ["--token", token]
    if lan:
        cmd.append("--lan")
    p = util.spawn_detached(cmd, util.home(),
                            {"OBRIX_SERVE_PANEL": "1", "PYTHONPATH": _paket_koku()},
                            util.logs_dir() / "panel.log")
    util.write_json(_pid_path(), {"pid": p, "port": port, "start": time.time(),
                                  "lan": lan, "token": token})
    if not util.wait_port(port, 10):
        return {"running": False, "port": port,
                "error": util.tail(util.logs_dir() / "panel.log", 8)}
    return {"running": True, "port": port, "token": token, "pid": p}


def stop() -> bool:
    p = pid()
    ok = True
    if p:
        ok = util.terminate(p, 5)
    try:
        _pid_path().unlink()
    except OSError:
        pass
    return ok


def _paket_koku() -> str:
    return str(Path(__file__).resolve().parent.parent)


# ---------------------------------------------------------------- sayfa
SAYFA = """<!doctype html>
<html lang="tr"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>obrix-serve</title>
<style>
  :root{--bg:#0e1116;--kart:#161b22;--cizgi:#26303b;--yazi:#d7dee7;--soluk:#8b98a8;
        --yesil:#3fb950;--kirmizi:#f85149;--mavi:#58a6ff;--sari:#d29922}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--yazi);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
  header{padding:20px 24px 8px;display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
  h1{font-size:19px;margin:0;letter-spacing:.4px}
  .surum{color:var(--soluk);font-size:12px}
  .tor{margin-left:auto;font-size:13px;color:var(--soluk)}
  main{padding:12px 24px 40px;display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(330px,1fr))}
  .kart{background:var(--kart);border:1px solid var(--cizgi);border-radius:12px;padding:16px}
  .ust{display:flex;align-items:center;gap:8px;margin-bottom:4px}
  .ad{font-weight:600;font-size:16px}
  .tur{font-size:11px;color:var(--soluk);border:1px solid var(--cizgi);border-radius:999px;padding:1px 8px}
  .nokta{margin-left:auto;width:9px;height:9px;border-radius:50%;background:var(--kirmizi)}
  .nokta.acik{background:var(--yesil);box-shadow:0 0 8px #3fb95088}
  .yol{font-size:12px;color:var(--soluk);word-break:break-all;margin-bottom:10px}
  a{color:var(--mavi);text-decoration:none;word-break:break-all}
  a:hover{text-decoration:underline}
  .adres{font-size:13px;margin:2px 0}
  .not{font-size:12px;color:var(--sari);margin-top:8px}
  .dugme{display:flex;gap:8px;margin-top:14px;flex-wrap:wrap}
  button{cursor:pointer;font:inherit;font-size:13px;padding:7px 13px;border-radius:8px;
         border:1px solid var(--cizgi);background:#1f2630;color:var(--yazi)}
  button:hover{border-color:#3d4b5c}
  button.ana{background:#1f6feb;border-color:#1f6feb}
  button.ana:hover{background:#2b7cf0}
  button.tehlike:hover{border-color:var(--kirmizi);color:var(--kirmizi)}
  .bos{color:var(--soluk);padding:30px 0}
  code{background:#0b0e12;padding:1px 5px;border-radius:5px;font-size:12px}
  footer{padding:0 24px 24px;color:var(--soluk);font-size:12px}
</style></head><body>
<header>
  <h1>obrix-serve</h1><span class="surum" id="surum"></span>
  <span class="tor" id="tor">tor: —</span>
</header>
<main id="izgara"><div class="bos">yükleniyor…</div></main>
<footer>Bu pano yalnız yönetici içindir. Siteleri başlatır/durdurur; yetkisiz erişime açmayın.</footer>
<script>
const TOKEN = __TOKEN__;
async function api(yol, secenek){
  const s = Object.assign({headers:{}}, secenek||{});
  if(TOKEN) s.headers['X-Token'] = TOKEN;
  const r = await fetch(yol, s);
  return await r.json();
}
function kac(t){ return t; }
function kart(s){
  const u = [];
  if(s.local) u.push(['yerel', s.local]);
  (s.lan||[]).forEach(x=>u.push(['ağ', x]));
  if(s.onion) u.push(['onion', 'http://'+s.onion]);
  const adresler = u.map(([e,a])=>`<div class="adres"><span style="color:var(--soluk)">${e}</span> <a href="${a}" target="_blank" rel="noreferrer">${a}</a></div>`).join('')
    || '<div class="adres" style="color:var(--soluk)">adres yok (site hiç başlatılmamış)</div>';
  const notlar = (s.notes||[]).map(n=>`<div class="not">${n}</div>`).join('')
               + (s.warnings||[]).map(n=>`<div class="not">! ${n}</div>`).join('');
  return `<div class="kart">
    <div class="ust"><span class="ad">${s.name}</span><span class="tur">${s.kind}</span>
      <span class="nokta ${s.running?'acik':''}" title="${s.running?'çalışıyor':'durdu'}"></span></div>
    <div class="yol">${s.path}</div>
    ${adresler}${notlar}
    <div class="dugme">
      ${s.running
        ? `<button class="tehlike" data-islem="stop" data-ad="${s.name}">Durdur</button>
           <button data-islem="restart" data-ad="${s.name}">Yeniden</button>`
        : `<button class="ana" data-islem="start" data-ad="${s.name}">Başlat</button>`}
      <button data-islem="onion" data-ad="${s.name}">${s.onion_enabled?'Onion kapat':'Onion aç'}</button>
    </div></div>`;
}
async function ciz(){
  const d = await api('/api/state');
  document.getElementById('surum').textContent = d.version;
  const t = d.tor;
  document.getElementById('tor').innerHTML = 'tor: ' + (t.running
    ? '<span style="color:var(--yesil)">çalışıyor</span>' + (t.bootstrapped?' · bootstrap %100':' · bağlanıyor')
    : '<span style="color:var(--soluk)">kapalı</span>');
  const iz = document.getElementById('izgara');
  iz.innerHTML = d.sites.length ? d.sites.map(kart).join('')
    : '<div class="bos">Henüz site eklenmedi. Terminalde: <code>obrix ekle /yol/site</code></div>';
}
document.addEventListener('click', async e=>{
  const b = e.target.closest('button[data-islem]');
  if(!b) return;
  b.disabled = true;
  const islem = b.dataset.islem, ad = b.dataset.ad;
  const yol = islem==='start' ? '/api/start' : islem==='stop' ? '/api/stop'
            : islem==='restart' ? '/api/restart' : '/api/onion';
  await api(yol, {method:'POST', body: JSON.stringify({name:ad})});
  await ciz();
  b.disabled = false;
});
ciz();
setInterval(ciz, 4000);
</script></body></html>
"""


def _sayfa(token: str | None) -> bytes:
    t = json.dumps(token) if token else "null"
    return SAYFA.replace("__TOKEN__", t).encode("utf-8")


# ---------------------------------------------------------------- sunucu
_LOG = util.Ring("panel", to_file=False)


class Isleyici(BaseHTTPRequestHandler):
    server_version = "obrix-serve-panel"
    token = None

    def _yetki(self) -> bool:
        if not self.token:
            return True
        q = parse_qs(urlparse(self.path).query)
        if q.get("t", [""])[0] == self.token:
            return True
        if self.headers.get("X-Token") == self.token:
            return True
        return False

    def _json(self, veri, kod: int = 200) -> None:
        govde = json.dumps(veri, ensure_ascii=False).encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(govde)

    def do_GET(self) -> None:  # noqa: N802
        yol = urlparse(self.path).path
        if yol in ("/", "/index.html"):
            if not self._yetki():
                self.send_error(403, "jeton gerekli: /?t=<jeton>")
                return
            govde = _sayfa(self.token)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(govde)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(govde)
            return
        if yol == "/api/state":
            if not self._yetki():
                self._json({"hata": "yetkisiz"}, 403)
                return
            from .site import Manager
            m = Manager()
            self._json({
                "version": util.VERSION,
                "sites": [s.status() for s in m.all()],
                "tor": tor.status(),
            })
            return
        self.send_error(404)

    def do_POST(self) -> None:  # noqa: N802
        if not self._yetki():
            self._json({"hata": "yetkisiz"}, 403)
            return
        yol = urlparse(self.path).path
        try:
            n = int(self.headers.get("Content-Length") or 0)
            veri = json.loads(self.rfile.read(n) or b"{}")
        except Exception:  # noqa: BLE001
            veri = {}
        ad = (veri.get("name") or "").strip()
        from .site import Manager
        m = Manager()
        try:
            if yol == "/api/start":
                self._json(m.start(ad))
            elif yol == "/api/stop":
                self._json(m.stop(ad))
            elif yol == "/api/restart":
                self._json(m.restart(ad))
            elif yol == "/api/onion":
                site = m.get(ad)
                hedef = not site.onion
                sonuc = m.set_onion(ad, hedef)
                if hedef and not tor.running():
                    tor.start()
                    tor.reload()
                self._json(sonuc)
            else:
                self._json({"hata": "bilinmeyen uç"}, 404)
        except KeyError as e:
            self._json({"hata": str(e)}, 404)
        except Exception as e:  # noqa: BLE001
            self._json({"hata": f"{type(e).__name__}: {e}"}, 500)

    def log_message(self, fmt, *args):
        _LOG.add(fmt % args)


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="obrix-serve panosu")
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--port", type=int, default=VARSAYILAN_PORT)
    ap.add_argument("--lan", action="store_true")
    ap.add_argument("--token", default=None)
    a = ap.parse_args(argv)
    if not a.serve:
        st = start(a.port, a.lan, a.token)
        print(json.dumps(st, ensure_ascii=False))
        return 0
    host = "0.0.0.0" if a.lan else "127.0.0.1"
    Isleyici.token = a.token or None
    httpd = ThreadingHTTPServer((host, a.port), Isleyici)
    print(f"pano http://{host}:{a.port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
