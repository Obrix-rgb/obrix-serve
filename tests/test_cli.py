"""Komut satırı testleri — gerçek `python -m obrixserve` süreçleri."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yardim  # noqa: E402


class KomutSatiri(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="obrix-cli-")
        self.env = dict(os.environ)
        self.env["OBRIX_SERVE_HOME"] = self._tmp.name
        self.env["PYTHONPATH"] = str(yardim.ROOT)
        self.env["NO_COLOR"] = "1"

    def tearDown(self):
        for s in ("c1", "c2"):
            self.calistir("durdur", s)
        self._tmp.cleanup()

    def calistir(self, *args: str, bekle: int = 60) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "obrixserve", *args],
                              capture_output=True, text=True, env=self.env,
                              cwd=str(yardim.ROOT), timeout=bekle)

    def test_surum(self):
        r = self.calistir("--surum")
        self.assertEqual(r.returncode, 0)
        self.assertIn("obrix-serve 1.0.0", r.stdout)

    def test_yardim(self):
        r = self.calistir()
        self.assertEqual(r.returncode, 0)
        self.assertIn("ekle", r.stdout)

    def test_ekle_liste_json(self):
        r = self.calistir("ekle", str(yardim.ornek("statik")), "--ad", "c1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("eklendi: c1", r.stdout)
        r = self.calistir("liste", "--json")
        veri = json.loads(r.stdout)
        self.assertEqual([s["name"] for s in veri], ["c1"])

    def test_tani(self):
        r = self.calistir("tani", str(yardim.ornek("php")))
        self.assertEqual(r.returncode, 0)
        self.assertIn("PHP", r.stdout)

    def test_baslat_durum_durdur(self):
        self.assertEqual(self.calistir("ekle", str(yardim.ornek("statik")), "--ad", "c2").returncode, 0)
        r = self.calistir("baslat", "c2")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("hazır", r.stdout)
        r = self.calistir("durum", "c2", "--json")
        st = json.loads(r.stdout)
        self.assertTrue(st["running"])
        self.assertTrue(yardim.getir(st["local"] + "/")[0] == 200)
        r = self.calistir("durdur", "c2")
        self.assertEqual(r.returncode, 0)
        st = json.loads(self.calistir("durum", "c2", "--json").stdout)
        self.assertFalse(st["running"])

    def test_bilinmeyen_site(self):
        r = self.calistir("baslat", "yok-boyle-site")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Site yok", r.stdout + r.stderr)

    def test_bos_baslat(self):
        r = self.calistir("baslat")
        self.assertEqual(r.returncode, 2)

    def test_sil(self):
        self.calistir("ekle", str(yardim.ornek("statik")), "--ad", "c1")
        r = self.calistir("sil", "c1")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(self.calistir("liste", "--json").stdout), [])

    def test_tor_durum_json(self):
        r = self.calistir("tor", "durum", "--json")
        self.assertEqual(r.returncode, 0)
        veri = json.loads(r.stdout)
        self.assertIn("running", veri)
        self.assertIn("services", veri)


if __name__ == "__main__":
    unittest.main()
