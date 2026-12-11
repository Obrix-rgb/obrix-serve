"""Çerçevesiz (stdlib) WSGI örneği — hiç bağımlılık yok.

obrix-serve bunu `wsgi.py` olarak tanır ve werkzeug (varsa) ya da wsgiref ile servis eder.
"""


def application(environ, start_response):
    yol = environ.get("PATH_INFO", "/")
    if yol == "/saglik":
        govde = b"ok"
        start_response("200 OK", [("Content-Type", "text/plain; charset=utf-8")])
        return [govde]
    html = (
        "<!doctype html><html lang='tr'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>WSGI örneği</title></head>"
        "<body style='background:#0e1116;color:#d7dee7;font:16px/1.6 system-ui,sans-serif;"
        "display:grid;place-items:center;min-height:100vh;margin:0'>"
        "<main style='max-width:34rem;padding:2rem'><h1>WSGI çalışıyor</h1>"
        f"<p>İstenen yol: <code>{yol}</code></p>"
        "<p>Bu uygulama yalnızca standart kütüphane kullanır.</p></main></body></html>"
    ).encode("utf-8")
    start_response("200 OK", [("Content-Type", "text/html; charset=utf-8"),
                              ("Content-Length", str(len(html)))])
    return [html]
