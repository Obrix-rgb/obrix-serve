"""Komut satırı arayüzü: `obrix ...`."""
from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
import time
from pathlib import Path

from . import detect, tor, util
from .site import Manager


# ---------------------------------------------------------------- biçim
def _tablo(basliklar: list[str], satirlar: list[list[str]]) -> str:
    if not satirlar:
        return util.dim("  (kayıt yok)")
    gen = [len(b) for b in basliklar]
    for s in satirlar:
        for i, h in enumerate(s):
            gen[i] = max(gen[i], len(h))
    out = ["  " + "  ".join(b.ljust(gen[i]) for i, b in enumerate(basliklar))]
    out.append("  " + "  ".join("─" * g for g in gen))
    for s in satirlar:
        out.append("  " + "  ".join(h.ljust(gen[i]) for i, h in enumerate(s)))
    return "\n".join(out)


def _nokta(acik: bool) -> str:
    return util.ok("● açık") if acik else util.dim("○ kapalı")


def _urls(st: dict) -> list[str]:
    u = []
    if st.get("local"):
        u.append(st["local"])
    u += st.get("lan") or []
    if st.get("onion"):
        u.append("http://" + st["onion"])
    return u


# ---------------------------------------------------------------- komutlar
def cmd_ekle(a) -> int:
    m = Manager()
    ortam = {}
    for e in a.ortam or []:
        if "=" not in e:
            print(util.err(f"Hatalı --ortam değeri: {e} (K=V olmalı)"))
            return 2
        k, v = e.split("=", 1)
        ortam[k.strip()] = v
    try:
        site = m.add(a.yol, name=a.ad, kind=a.tur, command=a.komut,
                     onion=a.tor, lan=not a.yalniz_yerel, docroot=a.belge, env=ortam)
    except (FileNotFoundError, ValueError) as e:
        print(util.err(str(e)))
        return 1
    plan = site.plan()
    print(util.ok(f"eklendi: {site.name}"))
    print(f"  yol   : {site.path}")
    print(f"  tür   : {detect.describe(plan)}")
    print(f"  komut : {' '.join(site.build(8000)[0])}")
    for n in plan.notes:
        print("  " + util.dim("• " + n))
    for w in plan.warnings:
        print("  " + util.warn("! " + w))
    print()
    print("başlatmak için: " + util.cyan(f"obrix baslat {site.name}"))
    return 0


def cmd_liste(a) -> int:
    m = Manager()
    if a.json:
        print(json.dumps(m.statuses(), ensure_ascii=False, indent=2))
        return 0
    satirlar = []
    for s in m.all():
        st = s.status()
        satirlar.append([
            s.name,
            detect.describe(s.plan()),
            _nokta(st["running"]),
            str(s.port or "-"),
            (st["onion"] or ("—" if not s.onion else "bekliyor")),
            util.human_uptime(st["uptime"]) if st["running"] else "-",
        ])
    print(_tablo(["AD", "TÜR", "DURUM", "PORT", "ONION", "SÜRE"], satirlar))
    torr = tor.status()
    print()
    print("Tor: " + (_nokta(torr["running"]) +
                     (util.dim(f"  ({torr['pid']})") if torr["pid"] else "") +
                     ("  ✓ bootstrap" if torr["bootstrapped"] else "")))
    return 0


def cmd_baslat(a) -> int:
    m = Manager()
    adlar = a.ad or (m.names() if a.hepsi else [])
    if not adlar:
        print(util.err("Başlatılacak site yazılmadı. `obrix baslat <ad> [<ad>...]` ya da `--hepsi`"))
        return 2
    rc = 0
    for ad in adlar:
        try:
            st = m.start(ad)
        except KeyError as e:
            print(util.err(str(e)))
            rc = 1
            continue
        if st.get("already"):
            print(util.dim(f"{ad}: zaten çalışıyor → {st['local']}"))
        elif st.get("ready"):
            print(util.ok(f"{ad}: hazır") + f"  {st['local']}")
        else:
            print(util.err(f"{ad}: port açılmadı (log: obrix log {ad})"))
            rc = 1
        for u in st.get("lan") or []:
            print("       yerel ağ: " + util.cyan(u))
        for n in st.get("notes") or []:
            if n.startswith("Süreç"):
                print("       " + util.err(n))
        for w in st.get("warnings") or []:
            print("       " + util.warn("! " + w))
        # onion istenmişse tor'u kaldır
        site = m.get(ad)
        if site.onion:
            rc = _onion_hazirla(m, site) or rc
    return rc


def _onion_hazirla(m: Manager, site) -> int:
    try:
        if not tor.running():
            print("       " + util.dim("tor başlatılıyor (ilk seferde ~30 sn)..."))
            st = tor.start()
            if not st.get("bootstrapped"):
                print("       " + util.warn("tor henüz ağa bağlanamadı: " + str(st.get("error", ""))))
        tor.reload()
        ad = tor.wait_address(site.name, 30 if not tor.status()["bootstrapped"] else 45)
    except Exception as e:  # noqa: BLE001
        print("       " + util.err(f"tor hatası: {e}"))
        return 1
    if ad:
        print("       onion    : " + util.cyan("http://" + ad))
        return 0
    print("       " + util.warn(f"{site.name} için onion adresi henüz yok (tor log: {tor.tor_log()})"))
    return 1


def cmd_durdur(a) -> int:
    m = Manager()
    adlar = a.ad or (m.names() if a.hepsi else [])
    if not adlar:
        print(util.err("Durdurulacak site yazılmadı."))
        return 2
    for ad in adlar:
        try:
            st = m.stop(ad)
        except KeyError as e:
            print(util.err(str(e)))
            continue
        print(util.ok(f"{ad}: durduruldu") if not st["running"] else util.err(f"{ad}: hâlâ çalışıyor"))
    return 0


def cmd_yeniden(a) -> int:
    m = Manager()
    st = m.restart(a.ad)
    print(util.ok(f"{a.ad}: yeniden başlatıldı") + f"  {st['local']}")
    return 0


def cmd_durum(a) -> int:
    m = Manager()
    if a.ad:
        st = m.get(a.ad).status()
        if a.json:
            print(json.dumps(st, ensure_ascii=False, indent=2))
            return 0
        print(util.bold(st["name"]))
        print(f"  durum : {_nokta(st['running'])}" + (f"  pid {st['pid']}" if st["pid"] else ""))
        print(f"  tür   : {detect.describe(m.get(a.ad).plan())}")
        print(f"  yol   : {st['path']}")
        if st["command"]:
            print(f"  komut : {' '.join(st['command'])}")
        for u in _urls(st):
            print(f"  adres : " + util.cyan(u))
        for n in st["notes"]:
            print("  " + util.dim("• " + n))
        for w in st["warnings"]:
            print("  " + util.warn("! " + w))
        return 0
    if a.json:
        print(json.dumps({"sites": m.statuses(), "tor": tor.status()},
                         ensure_ascii=False, indent=2))
        return 0
    return cmd_liste(argparse.Namespace(json=False))


def cmd_log(a) -> int:
    m = Manager()
    site = m.get(a.ad)
    p = site.log_file()
    if not p.exists():
        print(util.warn("log dosyası yok: " + str(p)))
        return 1
    print(util.tail(p, a.n))
    if a.takip:
        print(util.dim("… takip ediliyor (Ctrl+C ile çık)"))
        pozisyon = p.stat().st_size
        try:
            while True:
                time.sleep(0.5)
                boy = p.stat().st_size if p.exists() else 0
                if boy < pozisyon:      # log döndürüldü
                    pozisyon = 0
                if boy > pozisyon:
                    with open(p, "rb") as f:
                        f.seek(pozisyon)
                        parca = f.read()
                    pozisyon = boy
                    sys.stdout.write(parca.decode("utf-8", "replace"))
                    sys.stdout.flush()
        except KeyboardInterrupt:
            pass
    return 0


def cmd_tani(a) -> int:
    root = Path(a.yol).expanduser().resolve()
    try:
        plan = detect.detect(root, a.tur)
    except Exception as e:  # noqa: BLE001
        print(util.err(str(e)))
        return 1
    print(util.bold("Tespit: " + detect.describe(plan)))
    print("  tür     : " + plan.kind)
    print("  komut   : " + " ".join(plan.cmd))
    print("  çalışma : " + str(plan.cwd))
    if plan.docroot:
        print("  belge   : " + str(plan.docroot))
    for n in plan.notes:
        print("  " + util.dim("• " + n))
    for w in plan.warnings:
        print("  " + util.warn("! " + w))
    return 0


def cmd_sil(a) -> int:
    m = Manager()
    try:
        m.remove(a.ad)
    except KeyError as e:
        print(util.err(str(e)))
        return 1
    print(util.ok(f"{a.ad}: kayıttan çıkarıldı (dosyalar silinmedi)"))
    return 0


def cmd_tor(a) -> int:
    m = Manager()
    if a.eylem == "durum":
        st = tor.status()
        if a.json:
            print(json.dumps(st, ensure_ascii=False, indent=2))
            return 0
        print("tor      : " + _nokta(st["running"]) + (f"  pid {st['pid']}" if st["pid"] else ""))
        print("ikili    : " + (st["binary"] or util.err("bulunamadı")))
        print("bootstrap: " + ("evet" if st["bootstrapped"] else "hayır"))
        print("torrc    : " + st["torrc"])
        print("log      : " + st["log"])
        if st["services"]:
            print("\n" + _tablo(["SİTE", "PORT", "ONION"],
                                [[s["name"], str(s["port"]), s["address"] or "—"]
                                 for s in st["services"]]))
        else:
            print(util.dim("\n  onion servisi tanımlı değil"))
        return 0
    if a.eylem == "baslat":
        try:
            st = tor.start()
        except RuntimeError as e:
            print(util.err(str(e)))
            return 1
        if st.get("bootstrapped"):
            print(util.ok("tor hazır") + util.dim(f"  ({st['waited']} sn)"))
        else:
            print(util.warn("tor başladı ama tam bağlanmadı: " + str(st.get("error", ""))))
        return 0 if st.get("bootstrapped") else 1
    if a.eylem == "durdur":
        ok = tor.stop()
        print(util.ok("tor durduruldu") if ok else util.err("tor durdurulamadı"))
        return 0 if ok else 1
    # aç / kapat
    if not a.ad:
        print(util.err("Site adı yazılmadı: obrix tor ac <site>"))
        return 2
    try:
        sonuc = m.set_onion(a.ad, a.eylem == "ac")
    except KeyError as e:
        print(util.err(str(e)))
        return 1
    if a.eylem == "kapat":
        print(util.ok(f"{a.ad}: onion kapatıldı"))
        return 0
    site = m.get(a.ad)
    if not site.running():
        print(util.warn(f"{a.ad} çalışmıyor; onion adresi site başlayınca çalışır"))
    if not tor.running():
        print(util.dim("tor başlatılıyor..."))
        st = tor.start()
        tor.reload()
    ad = tor.wait_address(a.ad, 90)
    if ad:
        print(util.ok(f"{a.ad}: onion açık") + "  " + util.cyan("http://" + ad))
        return 0
    print(util.warn("onion adresi henüz oluşmadı; `obrix tor durum` ile izleyin"))
    return 1


def cmd_panel(a) -> int:
    from . import panel
    if a.kapat:
        ok = panel.stop()
        print(util.ok("panel durduruldu") if ok else util.err("panel çalışmıyor"))
        return 0 if ok else 1
    if panel.running():
        print(util.dim("panel zaten çalışıyor: ") + util.cyan(f"http://127.0.0.1:{panel.port()}"))
        return 0
    st = panel.start(a.port, a.lan)
    if st.get("running"):
        print(util.ok("panel hazır") + "  " + util.cyan(f"http://127.0.0.1:{st['port']}"))
        if a.lan:
            for ip in util.lan_ips():
                print("  yerel ağ: " + util.cyan(f"http://{ip}:{st['port']}"))
            if st.get("token"):
                print("  jeton   : " + util.bold(st["token"]) + util.dim("  (?t=<jeton>)"))
        print(util.dim("  kapatmak için: obrix panel --kapat"))
        return 0
    print(util.err("panel açılamadı: " + str(st.get("error", ""))))
    return 1


# ---------------------------------------------------------------- ayrıştırıcı
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="obrix",
        description="obrix-serve — Python/PHP/Node/statik siteleri yerel ağda ve isteğe bağlı olarak Tor'da yayınlar.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""örnekler:
  obrix ekle ~/projeler/sitem --tor        # türü otomatik tanır
  obrix baslat sitem                        # yerel ağ + .onion
  obrix liste
  obrix tor ac sitem
  obrix panel                               # http://127.0.0.1:8383
""",
    )
    ap.add_argument("--surum", action="store_true", help="sürümü yaz")
    # NOT: dest "komut" olamaz — `ekle --komut` seçeneğiyle çakışır.
    alt = ap.add_subparsers(dest="alt_komut")

    p = alt.add_parser("ekle", help="site ekle")
    p.add_argument("yol")
    p.add_argument("--ad", "-a", default=None)
    p.add_argument("--tur", "-t", default="auto",
                   choices=["auto", "python", "django", "php", "node", "static"])
    p.add_argument("--komut", "-k", default=None, help="elle çalıştırma komutu")
    p.add_argument("--tor", action="store_true", help=".onion yayınını aç")
    p.add_argument("--yalniz-yerel", action="store_true", help="0.0.0.0 yerine 127.0.0.1'de dinle")
    p.add_argument("--belge", "-b", default=None, help="belge kökü (docroot)")
    p.add_argument("--ortam", "-o", action="append", metavar="K=V")
    p.set_defaults(func=cmd_ekle)

    p = alt.add_parser("liste", help="siteleri listele")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_liste)

    p = alt.add_parser("baslat", help="site(ler)i başlat")
    p.add_argument("ad", nargs="*")
    p.add_argument("--hepsi", action="store_true")
    p.set_defaults(func=cmd_baslat)

    p = alt.add_parser("durdur", help="site(ler)i durdur")
    p.add_argument("ad", nargs="*")
    p.add_argument("--hepsi", action="store_true")
    p.set_defaults(func=cmd_durdur)

    p = alt.add_parser("yeniden", help="yeniden başlat")
    p.add_argument("ad")
    p.set_defaults(func=cmd_yeniden)

    p = alt.add_parser("durum", help="ayrıntılı durum")
    p.add_argument("ad", nargs="?")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_durum)

    p = alt.add_parser("log", help="log göster")
    p.add_argument("ad")
    p.add_argument("-n", type=int, default=40)
    p.add_argument("-f", "--takip", action="store_true")
    p.set_defaults(func=cmd_log)

    p = alt.add_parser("tani", help="klasörü tanı (sunucu açmadan)")
    p.add_argument("yol")
    p.add_argument("--tur", "-t", default="auto")
    p.set_defaults(func=cmd_tani)

    p = alt.add_parser("sil", help="kayıttan çıkar")
    p.add_argument("ad")
    p.set_defaults(func=cmd_sil)

    p = alt.add_parser("tor", help="Tor / .onion yönetimi")
    p.add_argument("eylem", choices=["ac", "kapat", "durum", "baslat", "durdur"])
    p.add_argument("ad", nargs="?")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_tor)

    p = alt.add_parser("panel", help="tarayıcı panosu")
    p.add_argument("--port", type=int, default=8383)
    p.add_argument("--lan", action="store_true")
    p.add_argument("--kapat", action="store_true")
    p.set_defaults(func=cmd_panel)

    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)
    if getattr(a, "surum", False):
        print(f"{util.APP} {util.VERSION}")
        return 0
    if not getattr(a, "alt_komut", None):
        ap.print_help()
        return 0
    try:
        return a.func(a)
    except KeyboardInterrupt:
        print()
        return 130
    except KeyError as e:
        print(util.err(str(e).strip("'\"")))
        return 1
    except Exception as e:  # noqa: BLE001
        print(util.err(f"hata: {type(e).__name__}: {e}"))
        if os.environ.get("OBRIX_DEBUG"):
            raise
        return 1


if __name__ == "__main__":
    sys.exit(main())
