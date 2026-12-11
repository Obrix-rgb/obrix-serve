"""Yönetilen Tor süreci ve .onion gizli servisleri.

Tek bir tor süreci, onion'i açık bütün siteler için ayrı HiddenService tanımı
taşır. Site eklendiğinde/çıkarıldığında ya da portu değiştiğinde torrc yeniden
yazılır ve süreç SIGHUP ile yeniden yüklenir (tor, HS listesini çalışırken
değiştirmeye izin verir).
"""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from . import util

HS_PORT = 80          # .onion adresinde dinlenen port (80 → adreste port yazılmaz)
BOOTSTRAP_LINE = "Bootstrapped 100%"


# ---------------------------------------------------------------- durum okuma
def _onion_sites() -> list[dict]:
    """sites.json'dan onion'i açık ve portu belli siteler."""
    ham = util.read_json(util.state_file(), {})
    out = []
    for ad, d in (ham.get("sites") or {}).items():
        if not d.get("onion"):
            continue
        port = int(d.get("port") or 0)
        if port <= 0:
            continue
        out.append({"name": ad, "port": port})
    return sorted(out, key=lambda x: x["name"])


def hs_dir(name: str) -> Path:
    d = util.tor_dir() / "hs" / name
    d.mkdir(parents=True, exist_ok=True)
    try:
        d.chmod(0o700)
    except OSError:
        pass
    return d


def torrc_path() -> Path:
    return util.tor_dir() / "torrc"


def tor_log() -> Path:
    return util.tor_dir() / "tor.log"


def data_dir() -> Path:
    d = util.tor_dir() / "data"
    d.mkdir(parents=True, exist_ok=True)
    try:
        d.chmod(0o700)
    except OSError:
        pass
    return d


# ---------------------------------------------------------------- yapılandırma
def torrc_text() -> str:
    satirlar = [
        "# obrix-serve tarafından üretildi — elle düzenlemeyin",
        "SocksPort 0",
        "ControlPort 0",
        "DataDirectory " + str(data_dir()),
        "Log notice file " + str(tor_log()),
        "Log warn stdout",
        "ClientOnly 1",
    ]
    for s in _onion_sites():
        satirlar += [
            "",
            "# site: " + s["name"],
            "HiddenServiceDir " + str(hs_dir(s["name"])),
            "HiddenServiceVersion 3",
            "HiddenServicePort %d 127.0.0.1:%d" % (HS_PORT, s["port"]),
        ]
    return "\n".join(satirlar) + "\n"


def ensure_config() -> Path:
    p = torrc_path()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(torrc_text(), "utf-8")
    os.replace(tmp, p)
    return p


# ---------------------------------------------------------------- süreç
def _pid_path() -> Path:
    return util.pids_dir() / "tor.json"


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
    if env and b"OBRIX_SERVE_TOR=1" not in env.split(b"\0"):
        return False
    return True


def binary() -> str | None:
    return util.which("tor")


def verify() -> tuple[bool, str]:
    """`tor --verify-config` ile torrc'yi denetler."""
    tor = binary()
    if not tor:
        return False, "tor bulunamadı"
    ensure_config()
    import subprocess
    r = subprocess.run([tor, "-f", str(torrc_path()), "--verify-config"],
                       capture_output=True, text=True, timeout=40)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def start(bekle: float = 120.0) -> dict:
    """Tor'u başlatır ve %100 bootstrap olana kadar (en fazla `bekle` sn) bekler."""
    tor = binary()
    if not tor:
        raise RuntimeError("tor kurulu değil: `apt install tor` (Termux: `pkg install tor`)")
    if running():
        return {"running": True, "already": True, "pid": pid(),
                "bootstrapped": _bootstrapped()}
    ensure_config()
    out = util.tor_dir() / "tor.out"
    p = util.spawn_detached([tor, "-f", str(torrc_path())], util.tor_dir(),
                            {"OBRIX_SERVE_TOR": "1"}, out)
    util.write_json(_pid_path(), {"pid": p, "start": time.time()})
    bas = time.time()
    durum = {"running": True, "pid": p, "bootstrapped": False, "waited": 0.0}
    while time.time() - bas < bekle:
        if not util.pid_alive(p):
            durum.update(running=False,
                         error="tor süreci öldü: " + (util.tail(tor_log(), 12) or "log boş"))
            return durum
        if _bootstrapped():
            durum.update(bootstrapped=True, waited=round(time.time() - bas, 1))
            return durum
        time.sleep(0.5)
    durum.update(waited=round(time.time() - bas, 1),
                 error="Süre doldu; tor ağa bağlanamadı (log:" + str(tor_log()) + ")")
    return durum


def _bootstrapped() -> bool:
    return BOOTSTRAP_LINE in (util.tail(tor_log(), 400) or "")


def reload() -> bool:
    """torrc'yi yeniden yazar; tor çalışıyorsa SIGHUP gönderir."""
    ensure_config()
    p = pid()
    if not running() or not p:
        return False
    import signal
    try:
        os.kill(p, signal.SIGHUP)
        return True
    except OSError:
        return False


def stop() -> bool:
    p = pid()
    ok = True
    if p:
        ok = util.terminate(p, 10)
    try:
        _pid_path().unlink()
    except OSError:
        pass
    return ok


# ---------------------------------------------------------------- adresler
def address(name: str) -> str | None:
    p = util.tor_dir() / "hs" / name / "hostname"
    try:
        ad = p.read_text("utf-8").strip()
        return ad or None
    except OSError:
        return None


def wait_address(name: str, seconds: float = 60.0) -> str | None:
    bitis = time.time() + seconds
    while time.time() < bitis:
        ad = address(name)
        if ad:
            return ad
        time.sleep(0.5)
    return None


def status() -> dict:
    return {
        "running": running(),
        "pid": pid(),
        "bootstrapped": _bootstrapped(),
        "binary": binary(),
        "torrc": str(torrc_path()),
        "log": str(tor_log()),
        "services": [{"name": s["name"], "port": s["port"], "address": address(s["name"])}
                     for s in _onion_sites()],
    }


def available() -> bool:
    return binary() is not None and shutil.which("tor") is not None
