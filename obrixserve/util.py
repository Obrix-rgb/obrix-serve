"""Küçük yardımcılar: dizinler, port, IP, log halkası, JSON, renk."""
from __future__ import annotations

import collections
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

APP = "obrix-serve"
VERSION = "1.0.0"


# ---------------------------------------------------------------- dizinler
def home() -> Path:
    """Veri dizini (ayarlar, tor, loglar). OBRIX_SERVE_HOME ile değiştirilebilir."""
    p = os.environ.get("OBRIX_SERVE_HOME")
    if p:
        d = Path(p).expanduser()
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")
        d = Path(base) / APP
    d.mkdir(parents=True, exist_ok=True)
    return d


def logs_dir() -> Path:
    d = home() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def pids_dir() -> Path:
    d = home() / "pids"
    d.mkdir(parents=True, exist_ok=True)
    return d


def tor_dir() -> Path:
    d = home() / "tor"
    d.mkdir(parents=True, exist_ok=True)
    return d


def state_file() -> Path:
    return home() / "sites.json"


# ---------------------------------------------------------------- json
def read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text("utf-8"))
    except Exception:
        return {} if default is None else default


def write_json(path: Path, data) -> None:
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------- ağ
def free_port(preferred: int | None = None, host: str = "127.0.0.1") -> int:
    """Boş bir TCP portu döndürür (preferred uygunsa onu)."""
    if preferred and port_free(preferred, host):
        return int(preferred)
    s = socket.socket()
    try:
        s.bind((host, 0))
        return s.getsockname()[1]
    finally:
        s.close()


def pick_port(preferred: int | None = None, host: str = "0.0.0.0",
              start: int = 8000, end: int = 8999) -> int:
    """Tercih edilen port boşsa onu, değilse 8000-8999 arası ilk boşu, o da yoksa rastgele."""
    if preferred and port_free(preferred, host):
        return int(preferred)
    for p in range(start, end + 1):
        if port_free(p, host):
            return p
    return free_port(None, "127.0.0.1")


def port_free(port: int, host: str = "127.0.0.1") -> bool:
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind((host, int(port)))
        return True
    except OSError:
        return False
    finally:
        s.close()


def port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.4) -> bool:
    """Portta biri dinliyor mu?"""
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def lan_ips() -> list[str]:
    """Bu makinenin yerel ağdaki IPv4 adresleri (öncelik sırasıyla)."""
    ips: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))  # paket gönderilmez, sadece rota seçilir
        ip = s.getsockname()[0]
        s.close()
        if not ip.startswith("127."):
            ips.append(ip)
    except OSError:
        pass
    try:
        out = subprocess.run(
            ["ip", "-4", "-o", "addr", "show", "scope", "global"],
            capture_output=True, text=True, timeout=3,
        ).stdout
        for line in out.splitlines():
            parts = line.split()
            for i, tok in enumerate(parts):
                if tok == "inet" and i + 1 < len(parts):
                    ip = parts[i + 1].split("/")[0]
                    if ip not in ips:
                        ips.append(ip)
    except Exception:
        pass
    if not ips:
        try:
            ips = [a for a in socket.gethostbyname_ex(socket.gethostname())[2]
                   if not a.startswith("127.")]
        except OSError:
            pass
    return ips or ["127.0.0.1"]


def wait_port(port: int, seconds: float = 10.0, host: str = "127.0.0.1") -> bool:
    bitis = time.time() + seconds
    while time.time() < bitis:
        if port_open(port, host):
            return True
        time.sleep(0.15)
    return False


# ---------------------------------------------------------------- süreç
def which(*names: str) -> str | None:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def pid_env(pid: int) -> bytes:
    """Linux'te /proc/<pid>/environ; başka platformda boş."""
    try:
        return Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return b""


def spawn_detached(cmd: list[str], cwd, env: dict, log_path: Path) -> int:
    """Süreci oturumdan kopuk başlatır; CLI kapansa da yaşamaya devam eder."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if log_path.exists() and log_path.stat().st_size > 8 * 1024 * 1024:
            log_path.replace(log_path.with_suffix(".log.1"))
    except OSError:
        pass
    f = open(log_path, "ab", buffering=0)
    try:
        p = subprocess.Popen(
            cmd, cwd=str(cwd), env={**os.environ, **{k: str(v) for k, v in env.items()}},
            stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
            start_new_session=True, close_fds=True,
        )
    finally:
        f.close()
    return p.pid


def terminate(pid: int, timeout: float = 6.0) -> bool:
    """Süreç grubunu nazikçe, olmazsa zorla kapatır."""
    import signal

    if not pid_alive(pid):
        return True
    try:
        pgid = os.getpgid(pid)
    except OSError:
        pgid = pid
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
        except OSError:
            try:
                os.kill(pid, sig)
            except OSError:
                return True
        bitis = time.time() + timeout if sig == signal.SIGTERM else time.time() + 2
        while time.time() < bitis:
            if not pid_alive(pid):
                return True
            time.sleep(0.1)
    return not pid_alive(pid)


def human_uptime(seconds: float) -> str:
    seconds = max(0, int(seconds))
    g, kalan = divmod(seconds, 86400)
    s, kalan = divmod(kalan, 3600)
    d, s2 = divmod(kalan, 60)
    if g:
        return f"{g}g {s}s"
    if s:
        return f"{s}s {d}dk"
    if d:
        return f"{d}dk {s2}sn"
    return f"{s2}sn"


# ---------------------------------------------------------------- log
class Ring:
    """Son N satırı bellekte tutan, istenirse dosyaya da yazan log kutusu."""

    def __init__(self, name: str, limit: int = 800, to_file: bool = True):
        self.name = name
        self.lines: collections.deque[str] = collections.deque(maxlen=limit)
        self._lock = threading.Lock()
        self.path = logs_dir() / f"{name}.log" if to_file else None

    def add(self, line: str) -> None:
        line = line.rstrip("\n")
        ts = time.strftime("%H:%M:%S")
        with self._lock:
            self.lines.append(f"{ts} {line}")
            if self.path:
                try:
                    with open(self.path, "a", encoding="utf-8") as f:
                        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}\n")
                except OSError:
                    pass

    def text(self, n: int = 200) -> str:
        with self._lock:
            return "\n".join(list(self.lines)[-n:])


def tail(path: Path, n: int = 40) -> str:
    """Dosyanın son n satırı."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            boy = f.tell()
            blok = 8192
            veri = b""
            while boy > 0 and veri.count(b"\n") <= n:
                adim = min(blok, boy)
                boy -= adim
                f.seek(boy)
                veri = f.read(adim) + veri
        satirlar = veri.decode("utf-8", "replace").splitlines()
        return "\n".join(satirlar[-n:])
    except OSError:
        return ""


# ---------------------------------------------------------------- renk
def _isatty() -> bool:
    try:
        return sys.stdout.isatty()
    except Exception:
        return False


_COLOR = os.environ.get("NO_COLOR") is None and _isatty()


def c(text: str, code: str) -> str:
    if not _COLOR:
        return text
    return f"\033[{code}m{text}\033[0m"


def ok(t: str) -> str:
    return c(t, "32")


def warn(t: str) -> str:
    return c(t, "33")


def err(t: str) -> str:
    return c(t, "31")


def dim(t: str) -> str:
    return c(t, "2")


def bold(t: str) -> str:
    return c(t, "1")


def cyan(t: str) -> str:
    return c(t, "36")
