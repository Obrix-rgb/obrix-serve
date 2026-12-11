#!/usr/bin/env python3
"""obrix-serve çalıştırıcısı (bağımsız).

Bir Python web uygulamasını (Flask / FastAPI / herhangi bir WSGI-ASGI uygulaması /
uygulama fabrikası) ya da statik bir klasörü verilen adres ve portta ayağa kaldırır.

Bu dosya bilerek kendi başına çalışır: sitenin sanal ortamındaki python ile
çağrılır ve obrixserve paketine ihtiyaç duymaz. Yalnızca standart kütüphane
(+ sitenin kendi çerçevesi) kullanılır.

Kullanım:
    python runner.py --root /yol/site --host 0.0.0.0 --port 8000 [--entry app.py]
    python runner.py --static --root /yol/site --host 0.0.0.0 --port 8000
    python runner.py --root /yol/site --probe        # sadece ne bulduğunu yaz
"""
import argparse
import importlib
import inspect
import json
import os
import sys
import traceback
from pathlib import Path

ADAY_MODULLER = ["app", "main", "application", "wsgi", "asgi", "server",
                 "index", "site", "run", "api", "webapp"]
ADAY_ALT_KLASORLER = ["app", "src", "backend", "server", "api", "core"]
NITELIKLER = ["app", "application", "asgi_app", "wsgi_app", "handler", "api", "server"]
FABRIKA = ["create_app", "make_app", "get_app", "create_application", "make_application"]


def log(*parcalar):
    print("obrix-runner:", *parcalar, flush=True)


def yolu_hazirla(root, entry):
    root = Path(root).resolve()
    os.chdir(str(root))
    if entry:
        p = (root / entry).resolve()
        sys.path.insert(0, str(p.parent))
        return [p.stem]
    # önce kök, sonra olası alt klasörler (kök öncelikli olsun diye en son eklenir)
    for d in reversed(ADAY_ALT_KLASORLER):
        alt = root / d
        if alt.is_dir() and str(alt) not in sys.path:
            sys.path.insert(0, str(alt))
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return list(ADAY_MODULLER)


def uygulamayi_bul(root, entry, strict=True):
    """(modül, nesne, tür) döndürür; bulunamazsa (None, None, None)."""
    hatalar = []
    for ad in yolu_hazirla(root, entry):
        try:
            mod = importlib.import_module(ad)
        except Exception as e:  # noqa: BLE001
            hatalar.append((ad, e))
            continue
        for nit in NITELIKLER:
            obj = getattr(mod, nit, None)
            if obj is not None and callable(obj):
                return mod, obj, sinifla(obj)
        for fab in FABRIKA:
            fn = getattr(mod, fab, None)
            if callable(fn):
                try:
                    obj = fn()
                except Exception as e:  # noqa: BLE001
                    hatalar.append((f"{ad}.{fab}()", e))
                    continue
                if callable(obj):
                    log("uygulama fabrikası kullanıldı:", "%s.%s()" % (ad, fab))
                    return mod, obj, sinifla(obj)
        # modülün kendisi çağrılabilir mi? (nadir)
        if callable(mod):
            return mod, mod, sinifla(mod)
    if strict:
        log("Uygulama nesnesi bulunamadı (app/application). Denenenler:")
        for ad, e in hatalar:
            log("  %-28s %s: %s" % (ad, type(e).__name__, str(e).splitlines()[0][:120]))
    return None, None, None


def sinifla(obj):
    """'flask' | 'asgi' | 'wsgi' | None"""
    try:
        mro = type(obj).__mro__
    except Exception:  # noqa: BLE001
        return None
    adlar = [c.__name__ for c in mro]
    modlar = set(getattr(c, "__module__", "").split(".")[0] for c in mro)
    if "FastAPI" in adlar or "Starlette" in adlar or "fastapi" in modlar or "starlette" in modlar:
        return "asgi"
    if "Flask" in adlar or "flask" in modlar:
        return "flask"
    if "Quart" in adlar or "quart" in modlar:
        return "asgi"
    if not callable(obj):
        return None
    try:
        params = inspect.signature(obj).parameters
    except (TypeError, ValueError):
        return None
    n = len([p for p in params.values() if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    if n == 2:
        return "wsgi"
    if n == 1:
        return "asgi"  # scope -> (send, receive) bekleyen ASGI uygulaması olabilir
    return None


# ---------------------------------------------------------------- sunucular
def flask_sun(app, host, port):
    log("Flask uygulaması çalışıyor")
    app.run(host=host, port=int(port), debug=False, use_reloader=False, threaded=True)


def asgi_sun(app, host, port):
    try:
        import uvicorn
    except ImportError:
        log("HATA: ASGI/FastAPI uygulaması için uvicorn gerekli. "
            "`.venv/bin/pip install uvicorn` çalıştırın.")
        raise SystemExit(3)
    log("ASGI uygulaması uvicorn ile çalışıyor")
    uvicorn.run(app, host=host, port=int(port), log_level="info")


def wsgi_sun(app, host, port):
    try:
        from werkzeug.serving import run_simple  # Flask ile birlikte gelir
        log("WSGI uygulaması werkzeug ile çalışıyor (çok iş parçacıklı)")
        run_simple(host, int(port), app, threaded=True,
                   use_reloader=False, use_debugger=False)
        return
    except ImportError:
        pass
    from wsgiref.simple_server import WSGIServer, make_server
    from socketserver import ThreadingMixIn

    class Iplikli(ThreadingMixIn, WSGIServer):
        daemon_threads = True

    log("WSGI uygulaması wsgiref ile çalışıyor (werkzeug yok)")
    with make_server(host, int(port), app, server_class=Iplikli) as httpd:
        httpd.serve_forever()


def statik_sun(root, host, port):
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    root = Path(root).resolve()
    if not root.is_dir():
        log("HATA: klasör yok:", root)
        raise SystemExit(2)

    class Isleyici(SimpleHTTPRequestHandler):
        server_version = "obrix-serve/1.0"
        sys_version = ""

        def log_message(self, fmt, *args):
            log("%s - %s" % (self.address_string(), fmt % args))

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            super().end_headers()

    log("Statik sunucu:", root)
    httpd = ThreadingHTTPServer((host, int(port)), partial(Isleyici, directory=str(root)))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


# ---------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description="obrix-serve çalıştırıcısı")
    ap.add_argument("--root", default=".", help="site klasörü")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", default="8000")
    ap.add_argument("--entry", default=None, help="giriş dosyası (örn. app.py)")
    ap.add_argument("--static", action="store_true", help="statik dosya sunucusu")
    ap.add_argument("--probe", action="store_true", help="sadece tespiti yaz, sunucu açma")
    a = ap.parse_args(argv)

    if a.static:
        statik_sun(a.root, a.host, a.port)
        return 0

    mod, obj, tur = uygulamayi_bul(a.root, a.entry)
    if a.probe:
        print(json.dumps({
            "bulundu": obj is not None,
            "modul": getattr(mod, "__name__", None),
            "nesne": type(obj).__name__ if obj is not None else None,
            "tur": tur,
        }, ensure_ascii=False))
        return 0 if obj is not None else 1
    if obj is None:
        log("Python uygulaması bulunamadı; statik sunucuya düşülüyor")
        statik_sun(a.root, a.host, a.port)
        return 0

    log("uygulama:", "modül=%s nesne=%s tür=%s" % (getattr(mod, "__name__", "?"),
                                                  type(obj).__name__, tur))
    try:
        if tur == "flask":
            flask_sun(obj, a.host, a.port)
        elif tur == "asgi":
            asgi_sun(obj, a.host, a.port)
        elif tur == "wsgi":
            wsgi_sun(obj, a.host, a.port)
        else:
            log("Nesne türü tanınmadı (%s); WSGI olarak denenecek" % type(obj).__name__)
            wsgi_sun(obj, a.host, a.port)
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
