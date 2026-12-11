"""Site kaydı ve süreç yönetimi."""
from __future__ import annotations

import json
import os
import shlex
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import detect, tor, util


@dataclass
class Site:
    name: str
    path: str
    kind: str = "auto"
    port: int = 0
    command: str | None = None      # elle komut (isteğe bağlı)
    env: dict[str, str] = field(default_factory=dict)
    onion: bool = False             # Tor üzerinden .onion yayını
    lan: bool = True                # yerel ağa aç (0.0.0.0); False → yalnız 127.0.0.1
    docroot: str | None = None
    created: float = field(default_factory=time.time)
    notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    # ------------------------------------------------------------ serileştirme
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Site":
        alanlar = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in alanlar})

    # ------------------------------------------------------------ yollar
    @property
    def root(self) -> Path:
        return Path(self.path)

    @property
    def host(self) -> str:
        return "0.0.0.0" if self.lan else "127.0.0.1"

    def log_file(self) -> Path:
        return util.logs_dir() / f"{self.name}.log"

    # ------------------------------------------------------------ komut
    def plan(self) -> detect.Plan:
        if self.command:
            cmd = shlex.split(self.command)
            p = detect.Plan(kind="custom", cmd=cmd, cwd=self.root, docroot=self.root,
                            notes=["Elle verilen komut"])
        else:
            p = detect.detect(self.root, self.kind)
        if self.docroot:
            p.docroot = Path(self.docroot)
            p.cwd = Path(self.docroot)
        return p

    def build(self, port: int) -> tuple[list[str], Path, dict, detect.Plan]:
        p = self.plan()
        pydir = detect._venv_python(self.root)
        tokens = {
            "python": pydir,
            "node": util.which("node") or "node",
            "php": util.which("php") or "php",
            "path": str(self.root),
            "docroot": str(p.docroot or self.root),
            "host": self.host,
            "port": str(port),
        }
        cmd = [_fill(x, tokens) for x in p.cmd]
        env = {k: _fill(str(v), tokens) for k, v in p.env.items()}
        env.update({k: _fill(str(v), tokens) for k, v in self.env.items()})
        env.setdefault("PORT", str(port))
        env.setdefault("HOST", self.host)
        env["OBRIX_SERVE_SITE"] = self.name
        env["PYTHONUNBUFFERED"] = "1"
        return cmd, Path(p.cwd), env, p

    # ------------------------------------------------------------ süreç
    def pid(self) -> int | None:
        return _read_pid(self.name)

    def running(self) -> bool:
        pid = self.pid()
        if not pid:
            return False
        if not util.pid_alive(pid):
            return False
        # PID gerçekten bizim sürecimiz mi? (yeniden kullanılmış PID'leri ele)
        env = util.pid_env(pid)
        if env and f"OBRIX_SERVE_SITE={self.name}".encode() not in env.split(b"\0"):
            return False
        return True

    def start(self, extra_wait: float = 12.0) -> dict:
        if self.running():
            return self.status(already=True)
        port = util.pick_port(self.port or None, self.host if self.lan else "127.0.0.1")
        self.port = port
        cmd, cwd, env, plan = self.build(port)
        self.notes = list(plan.notes)
        self.warnings = list(plan.warnings)
        if plan.docroot:
            self.docroot = str(plan.docroot)
        pid = util.spawn_detached(cmd, cwd, env, self.log_file())
        _write_pid(self.name, pid, cmd, port)
        _save_site(self)
        hazir = util.wait_port(port, extra_wait, "127.0.0.1")
        if not hazir and not util.pid_alive(pid):
            # süreç hemen öldü → logun sonu hatayı gösterir
            self.notes = list(self.notes) + [
                "Süreç başlar başlamaz sonlandı: " + (util.tail(self.log_file(), 8) or "log boş")]
        self._tor_sync()
        st = self.status()
        st["ready"] = hazir
        return st

    def stop(self) -> dict:
        pid = self.pid()
        if pid:
            util.terminate(pid)
        _clear_pid(self.name)
        self._tor_sync()
        return self.status()

    def restart(self) -> dict:
        self.stop()
        time.sleep(0.3)
        return self.start()

    def _tor_sync(self) -> None:
        try:
            if tor.running():
                tor.reload()
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ durum
    def status(self, already: bool = False) -> dict:
        pid = self.pid()
        calisiyor = self.running()
        rec = _read_pid_record(self.name)
        uptime = time.time() - rec.get("start", time.time()) if calisiyor else 0
        st = {
            "name": self.name,
            "path": str(self.root),
            "kind": self.kind,
            "command": rec.get("cmd"),
            "port": self.port,
            "pid": pid if calisiyor else None,
            "running": calisiyor,
            "already": already,
            "uptime": uptime,
            "onion_enabled": self.onion,
            "local": f"http://127.0.0.1:{self.port}" if self.port else None,
            "lan": [f"http://{ip}:{self.port}" for ip in util.lan_ips()] if (self.lan and self.port) else [],
            "onion": tor.address(self.name) if self.onion else None,
            "notes": list(self.notes),
            "warnings": list(self.warnings),
        }
        return st


def _fill(metin: str, tokens: dict) -> str:
    for k, v in tokens.items():
        metin = metin.replace("{%s}" % k, v)
    return metin


# ---------------------------------------------------------------- pid dosyaları
def _pid_path(name: str) -> Path:
    return util.pids_dir() / f"{name}.json"


def _write_pid(name: str, pid: int, cmd: list, port: int) -> None:
    util.write_json(_pid_path(name), {
        "pid": pid, "cmd": cmd, "port": port, "start": time.time(),
    })


def _read_pid_record(name: str) -> dict:
    return util.read_json(_pid_path(name), {})


def _read_pid(name: str) -> int | None:
    try:
        return int(_read_pid_record(name).get("pid", 0)) or None
    except (TypeError, ValueError):
        return None


def _clear_pid(name: str) -> None:
    try:
        _pid_path(name).unlink()
    except OSError:
        pass


# ---------------------------------------------------------------- durum dosyası
def _load() -> dict[str, Site]:
    ham = util.read_json(util.state_file(), {})
    siteler = {}
    for ad, d in (ham.get("sites") or {}).items():
        try:
            siteler[ad] = Site.from_dict(d)
        except Exception:  # noqa: BLE001
            continue
    return siteler


def _save_all(siteler: dict[str, Site]) -> None:
    util.write_json(util.state_file(), {
        "version": util.VERSION,
        "sites": {ad: s.to_dict() for ad, s in siteler.items()},
    })


def _save_site(site: Site) -> None:
    siteler = _load()
    siteler[site.name] = site
    _save_all(siteler)


# ---------------------------------------------------------------- yönetici
class Manager:
    """Tüm sitelerin kayıt defteri."""

    def __init__(self):
        self.sites: dict[str, Site] = _load()

    # ------------------------------------------------------------ liste
    def all(self) -> list[Site]:
        return sorted(self.sites.values(), key=lambda s: s.name)

    def get(self, name: str) -> Site:
        if name not in self.sites:
            raise KeyError(f"Site yok: {name}")
        return self.sites[name]

    def names(self) -> list[str]:
        return [s.name for s in self.all()]

    # ------------------------------------------------------------ ekle / sil
    def add(self, path: str, name: str | None = None, kind: str = "auto",
            command: str | None = None, onion: bool = False, lan: bool = True,
            docroot: str | None = None, env: dict | None = None) -> Site:
        root = Path(path).expanduser().resolve()
        if not root.is_dir():
            raise FileNotFoundError(f"Klasör yok: {root}")
        if not name:
            name = _slug(root.name) or "site"
        name = _slug(name)
        if name in self.sites:
            raise ValueError(f"'{name}' adlı site zaten var")
        site = Site(name=name, path=str(root), kind=kind, command=command,
                    onion=onion, lan=lan, docroot=docroot, env=dict(env or {}))
        plan = site.plan()
        site.notes, site.warnings = list(plan.notes), list(plan.warnings)
        if plan.docroot:
            site.docroot = str(plan.docroot)
        self.sites[name] = site
        _save_all(self.sites)
        return site

    def remove(self, name: str) -> None:
        site = self.get(name)
        if site.running():
            site.stop()
        if site.onion and tor.running():
            site.onion = False
            _save_all(self.sites)
            tor.reload()
        self.sites.pop(name)
        _save_all(self.sites)
        for p in (site.log_file(), _pid_path(name)):
            try:
                p.unlink()
            except OSError:
                pass

    # ------------------------------------------------------------ başlat / durdur
    def start(self, name: str) -> dict:
        site = self.get(name)
        return site.start()

    def stop(self, name: str) -> dict:
        return self.get(name).stop()

    def restart(self, name: str) -> dict:
        return self.get(name).restart()

    def start_all(self) -> list[dict]:
        return [self.start(s.name) for s in self.all()]

    def stop_all(self) -> list[dict]:
        return [self.stop(s.name) for s in self.all()]

    # ------------------------------------------------------------ tor
    def set_onion(self, name: str, acik: bool) -> dict:
        site = self.get(name)
        site.onion = bool(acik)
        _save_all(self.sites)
        tor.ensure_config()
        if acik and not tor.running():
            tor.start()
        else:
            tor.reload()
        return {"name": name, "onion": acik, "address": tor.address(name) if acik else None,
                "tor_running": tor.running()}

    def onion_list(self) -> list[dict]:
        out = []
        for s in self.all():
            if s.onion:
                out.append({"name": s.name, "onion": tor.address(s.name),
                            "port": s.port, "running": s.running()})
        return out

    # ------------------------------------------------------------ durum
    def statuses(self) -> list[dict]:
        return [s.status() for s in self.all()]


# ---------------------------------------------------------------- yardımcı
def _slug(metin: str) -> str:
    import re
    metin = metin.strip().lower()
    for a, b in (("ı", "i"), ("ğ", "g"), ("ü", "u"), ("ş", "s"), ("ö", "o"), ("ç", "c")):
        metin = metin.replace(a, b)
    metin = re.sub(r"[^a-z0-9._-]+", "-", metin).strip("-._")
    return metin[:40]
