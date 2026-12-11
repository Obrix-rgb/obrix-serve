"""Proje türünü tanır ve nasıl çalıştırılacağını söyler.

Dönen `Plan` bir komut şablonudur; şu yer tutucuları içerebilir:

    {python}   sitenin sanal ortamındaki (varsa) python yorumlayıcısı
    {node}     node yorumlayıcısı        {php}   php yorumlayıcısı
    {path}     sitenin kök klasörü       {docroot} yayınlanacak klasör
    {host}     dinlenecek adres (0.0.0.0) {port}  port numarası

Komut `manager.build_command()` içinde bunlarla doldurulur.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

RUNNER = Path(__file__).resolve().with_name("runner.py")

PY_ENTRIES = ["app.py", "main.py", "application.py", "wsgi.py", "asgi.py",
              "server.py", "run.py", "index.py", "site.py", "api.py"]
PY_SUBDIRS = ["app", "src", "backend", "server", "api", "core"]
STATIC_INDEX = ["index.html", "index.htm", "index.php"]


@dataclass
class Plan:
    kind: str
    cmd: list[str]
    cwd: Path
    env: dict[str, str] = field(default_factory=dict)
    docroot: Path | None = None
    notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- yardımcılar
def _venv_python(root: Path) -> str:
    """Sitenin kendi sanal ortamı varsa onun python'u, yoksa sistem python'u."""
    for rel in (".venv/bin/python", "venv/bin/python", "env/bin/python",
                ".venv/Scripts/python.exe", "venv/Scripts/python.exe"):
        p = root / rel
        if p.exists() and os.access(p, os.X_OK):
            return str(p)
    return sys.executable or "python3"


def _which(*names: str) -> str | None:
    import shutil
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def find_python_entry(root: Path) -> Path | None:
    for ad in PY_ENTRIES:
        p = root / ad
        if p.is_file():
            return p
    for d in PY_SUBDIRS:
        alt = root / d
        if not alt.is_dir():
            continue
        for ad in PY_ENTRIES:
            p = alt / ad
            if p.is_file():
                return p
    return None


def php_docroot(root: Path) -> Path:
    for d in ("public", "www", "htdocs", "web", "html"):
        alt = root / d
        if alt.is_dir() and any(alt.glob("*.php")):
            return alt
    return root


def looks_like_python(root: Path) -> bool:
    if (root / "manage.py").is_file():
        return True
    if find_python_entry(root):
        return True
    for ad in ("requirements.txt", "pyproject.toml", "setup.py", "Pipfile"):
        if (root / ad).is_file():
            return True
    return bool(list(root.glob("*.py")))


def looks_like_php(root: Path) -> bool:
    if (root / "composer.json").is_file():
        return True
    if (root / "index.php").is_file():
        return True
    return bool(list(root.glob("*.php"))) or bool(list(php_docroot(root).glob("*.php")))


def looks_like_node(root: Path) -> bool:
    return (root / "package.json").is_file()


# ---------------------------------------------------------------- tür planları
def python_plan(root: Path) -> Plan:
    py = _venv_python(root)
    notes: list[str] = []
    warnings: list[str] = []

    # 1) Django
    if (root / "manage.py").is_file():
        notes.append("Django projesi: manage.py runserver (--noreload)")
        notes.append("Statik dosyalar için --insecure açık; ALLOWED_HOSTS'un "
                     "alan adlarını (örn. .onion) kapsadığından emin olun.")
        return Plan(
            kind="python-django",
            cmd=[py, "manage.py", "runserver", "--noreload", "--insecure", "{host}:{port}"],
            cwd=root,
            env={"PYTHONUNBUFFERED": "1"},
            docroot=root,
            notes=notes,
            warnings=warnings,
        )

    # 2) Flask / FastAPI / WSGI / ASGI / fabrika fonksiyonu → akıllı çalıştırıcı
    entry = find_python_entry(root)
    cmd = [py, str(RUNNER), "--root", "{path}", "--host", "{host}", "--port", "{port}"]
    if entry:
        rel = entry.relative_to(root).as_posix()
        cmd += ["--entry", rel]
        notes.append(f"Python girişi: {rel}")
    else:
        notes.append("Python projesi: Flask/FastAPI/WSGI uygulaması aranacak")
    if ".venv" not in py and "venv" not in py:
        warnings.append("Sanal ortam bulunamadı; bağımlılıklar sistem python'unda "
                        "yoksa `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`")
    return Plan(kind="python", cmd=cmd, cwd=root,
                env={"PYTHONUNBUFFERED": "1"}, docroot=root,
                notes=notes, warnings=warnings)


def php_plan(root: Path) -> Plan:
    php = _which("php") or _which("php8", "php7")
    notes: list[str] = []
    warnings: list[str] = []
    if not php:
        warnings.append("php bulunamadı; `apt install php-cli` (veya termux: pkg install php)")
    docroot = php_docroot(root)
    if docroot != root:
        notes.append(f"Belge kökü: {docroot.name}/")
    cmd = [php or "php", "-S", "{host}:{port}", "-t", str(docroot)]
    # Ön denetleyici (front controller) kalıbı: her istek index.php'ye
    composer = (root / "composer.json").exists()
    index = docroot / "index.php"
    router = root / "router.php"
    if router.is_file():
        cmd.append(str(router))
        notes.append("Yönlendirici: router.php")
    elif index.is_file() and (composer or docroot != root):
        cmd.append(str(index))
        notes.append("Tüm istekler index.php üzerinden (front controller)")
    notes.append("PHP yerleşik sunucusu tek süreçlidir; ağır trafik için php-fpm/nginx gerekir.")
    return Plan(kind="php", cmd=cmd, cwd=root, docroot=docroot, notes=notes, warnings=warnings)


def node_plan(root: Path) -> Plan:
    npm = _which("npm")
    node = _which("node") or "node"
    notes: list[str] = []
    warnings: list[str] = []
    betik = None
    try:
        pkg = json.loads((root / "package.json").read_text("utf-8"))
    except Exception:
        pkg = {}
    scripts = pkg.get("scripts") or {}
    for ad in ("start", "dev", "serve", "preview"):
        if ad in scripts:
            betik = ad
            break
    if not (root / "node_modules").is_dir():
        warnings.append("node_modules yok; önce `npm install`")
    if betik and npm:
        notes.append(f"npm run {betik} (PORT/HOST ortam değişkenleri verilir)")
        return Plan(kind="node", cmd=[npm, "run", betik], cwd=root,
                    env={"PORT": "{port}", "HOST": "{host}",
                         "NODE_ENV": os.environ.get("NODE_ENV", "development")},
                    docroot=root, notes=notes, warnings=warnings)
    main = pkg.get("main")
    if main and (root / main).is_file() and betik is None:
        notes.append(f"package.json main: {main}")
        return Plan(kind="node", cmd=[node, main], cwd=root,
                    env={"PORT": "{port}", "HOST": "{host}"},
                    docroot=root, notes=notes, warnings=warnings)
    if not betik:
        warnings.append("package.json'da start/dev betiği yok; statik sunucuya düşüldü")
    return static_plan(root, extra=warnings)


def static_plan(root: Path, extra: list[str] | None = None) -> Plan:
    py = _venv_python(root)
    docroot = root
    for d in ("public", "dist", "build", "www", "site", "out"):
        alt = root / d
        if alt.is_dir() and alt.joinpath("index.html").is_file():
            docroot = alt
            break
    notes = ["Statik dosya sunucusu (dizin listeleme açık)"]
    if docroot != root:
        notes.append(f"Belge kökü: {docroot.name}/")
    return Plan(kind="static",
                cmd=[py, str(RUNNER), "--static", "--root", str(docroot),
                     "--host", "{host}", "--port", "{port}"],
                cwd=docroot, docroot=docroot, notes=notes,
                warnings=list(extra or []))


# ---------------------------------------------------------------- ana giriş
def detect(path: Path, kind: str = "auto") -> Plan:
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Klasör yok: {root}")
    if kind and kind != "auto":
        return _forced(root, kind)
    if looks_like_python(root):
        return python_plan(root)
    if looks_like_php(root):
        return php_plan(root)
    if looks_like_node(root):
        return node_plan(root)
    return static_plan(root)


def _forced(root: Path, kind: str) -> Plan:
    k = kind.lower()
    if k in ("python", "py"):
        return python_plan(root)
    if k in ("django",):
        p = python_plan(root)
        p.notes.append("tür elle 'django' seçildi")
        return p
    if k in ("php",):
        return php_plan(root)
    if k in ("node", "js", "npm"):
        return node_plan(root)
    if k in ("static", "statik", "html"):
        return static_plan(root)
    raise ValueError(f"Bilinmeyen tür: {kind} (python|php|node|static)")


def describe(plan: Plan) -> str:
    d = {"python": "Python", "python-django": "Django", "php": "PHP",
         "node": "Node.js", "static": "Statik"}.get(plan.kind, plan.kind)
    return d
