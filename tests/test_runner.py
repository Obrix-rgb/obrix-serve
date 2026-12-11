"""Çalıştırıcı (runner.py) testleri — gerçek HTTP sunucusu açar."""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yardim  # noqa: E402

RUNNER = yardim.ROOT / "obrixserve" / "runner.py"


def bos_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Calistirici(unittest.TestCase):
    def _basla(self, *args: str) -> tuple[subprocess.Popen, int]:
        port = bos_port()
        p = subprocess.Popen(
            [sys.executable, str(RUNNER), "--host", "127.0.0.1", "--port", str(port), *args],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        son = time.time() + 15
        while time.time() < son:
            if p.poll() is not None:
                cikti = p.stdout.read() if p.stdout else ""
                self.fail(f"runner öldü: {cikti}")
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
                return p, port
            except OSError:
                time.sleep(0.1)
        p.kill()
        self.fail("runner port açmadı")

    def _durdur(self, p: subprocess.Popen) -> None:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(5)
        if p.stdout:
            p.stdout.close()

    # ------------------------------------------------------------ statik
    def test_statik(self):
        p, port = self._basla("--static", "--root", str(yardim.ornek("statik")))
        try:
            kod, govde = yardim.getir(f"http://127.0.0.1:{port}/")
            self.assertEqual(kod, 200)
            self.assertIn("obrix-serve", govde)
        finally:
            self._durdur(p)

    def test_statik_dizin_listesi(self):
        p, port = self._basla("--static", "--root", str(yardim.ornek("statik")))
        try:
            kod, govde = yardim.getir(f"http://127.0.0.1:{port}/yok-boyle-dosya")
            self.assertEqual(kod, 404)
        finally:
            self._durdur(p)

    # ------------------------------------------------------------ wsgi
    def test_wsgi_calismaz_cevre_degil(self):
        p, port = self._basla("--root", str(yardim.ornek("wsgi")), "--entry", "wsgi.py")
        try:
            kod, govde = yardim.getir(f"http://127.0.0.1:{port}/saglik")
            self.assertEqual(kod, 200)
            self.assertEqual(govde.strip(), "ok")
            kod, govde = yardim.getir(f"http://127.0.0.1:{port}/deneme")
            self.assertEqual(kod, 200)
            self.assertIn("/deneme", govde)
        finally:
            self._durdur(p)

    # ------------------------------------------------------------ probe
    def test_probe_wsgi(self):
        r = subprocess.run(
            [sys.executable, str(RUNNER), "--root", str(yardim.ornek("wsgi")),
             "--entry", "wsgi.py", "--probe"],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        veri = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(veri["bulundu"])
        self.assertEqual(veri["tur"], "wsgi")

    def test_probe_flask_varsa(self):
        try:
            import flask  # noqa: F401
        except ImportError:
            self.skipTest("flask kurulu değil")
        r = subprocess.run(
            [sys.executable, str(RUNNER), "--root", str(yardim.ornek("flask")),
             "--entry", "app.py", "--probe"],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        veri = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(veri["tur"], "flask")

    def test_probe_bos_klasor(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run(
                [sys.executable, str(RUNNER), "--root", d, "--probe"],
                capture_output=True, text=True, timeout=30,
            )
        self.assertEqual(r.returncode, 1)
        self.assertIn('"bulundu": false', r.stdout)


if __name__ == "__main__":
    unittest.main()
