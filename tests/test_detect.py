"""Tür tespiti testleri (ağ gerektirmez)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yardim  # noqa: E402,F401

from obrixserve import detect  # noqa: E402


class Tespit(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="obrix-detect-")
        self.kok = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _yaz(self, rel: str, icerik: str = "") -> Path:
        p = self.kok / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(icerik, "utf-8")
        return p

    # ------------------------------------------------------------ statik
    def test_statik(self):
        self._yaz("index.html", "<h1>merhaba</h1>")
        plan = detect.detect(self.kok)
        self.assertEqual(plan.kind, "static")
        self.assertIn("--static", plan.cmd)
        self.assertEqual(plan.docroot, self.kok.resolve())

    def test_statik_dist_klasoru(self):
        self._yaz("dist/index.html", "x")
        plan = detect.detect(self.kok)
        self.assertEqual(plan.kind, "static")
        self.assertEqual(Path(plan.docroot).name, "dist")

    def test_bos_klasor_statik(self):
        plan = detect.detect(self.kok)
        self.assertEqual(plan.kind, "static")

    # ------------------------------------------------------------ php
    def test_php_kok(self):
        self._yaz("index.php", "<?php echo 1;")
        plan = detect.detect(self.kok)
        self.assertEqual(plan.kind, "php")
        self.assertIn("-S", plan.cmd)
        self.assertIn("{host}:{port}", plan.cmd)

    def test_php_public_docroot_ve_on_denetleyici(self):
        self._yaz("public/index.php", "<?php")
        plan = detect.detect(self.kok)
        self.assertEqual(plan.kind, "php")
        self.assertEqual(Path(plan.docroot).name, "public")
        # front controller: docroot != kök → index.php yönlendirici olarak eklenir
        self.assertTrue(plan.cmd[-1].endswith("index.php"))

    # ------------------------------------------------------------ python
    def test_python_app(self):
        self._yaz("app.py", "app = None\n")
        plan = detect.detect(self.kok)
        self.assertEqual(plan.kind, "python")
        self.assertIn("--entry", plan.cmd)
        self.assertIn("app.py", plan.cmd)

    def test_python_alt_klasor(self):
        self._yaz("backend/app.py", "app = None\n")
        plan = detect.detect(self.kok)
        self.assertEqual(plan.kind, "python")
        self.assertTrue(plan.cmd[plan.cmd.index("--entry") + 1].endswith("app.py"))

    def test_django(self):
        self._yaz("manage.py", "#!/usr/bin/env python\n")
        plan = detect.detect(self.kok)
        self.assertEqual(plan.kind, "python-django")
        self.assertIn("runserver", plan.cmd)
        self.assertIn("--noreload", plan.cmd)
        self.assertTrue(any("{host}:{port}" in x for x in plan.cmd))

    def test_python_venv_kullanilir(self):
        self._yaz("app.py", "app = None\n")
        venv = self.kok / ".venv" / "bin"
        venv.mkdir(parents=True)
        py = venv / "python"
        py.write_text("#!/bin/sh\n")
        py.chmod(0o755)
        plan = detect.detect(self.kok)
        self.assertEqual(plan.cmd[0], str(py))

    # ------------------------------------------------------------ node
    def test_node_start_betigi(self):
        self._yaz("package.json", json.dumps({"scripts": {"start": "node x.js"}}))
        self._yaz("x.js", "")
        plan = detect.detect(self.kok)
        self.assertEqual(plan.kind, "node")
        self.assertIn("start", plan.cmd)
        self.assertEqual(plan.env.get("PORT"), "{port}")

    def test_node_betiksiz_statike_duser(self):
        self._yaz("package.json", json.dumps({"name": "x"}))
        self._yaz("index.html", "x")
        plan = detect.detect(self.kok)
        self.assertEqual(plan.kind, "static")

    # ------------------------------------------------------------ zorlama
    def test_zorlanan_tur(self):
        self._yaz("index.html", "x")
        plan = detect.detect(self.kok, "php")
        self.assertEqual(plan.kind, "php")

    def test_bilinmeyen_tur(self):
        with self.assertRaises(ValueError):
            detect.detect(self.kok, "cobol")

    def test_olmayan_klasor(self):
        with self.assertRaises(FileNotFoundError):
            detect.detect(self.kok / "yok")

    # ------------------------------------------------------------ sıralama
    def test_python_php_karisik_python_kazanir(self):
        self._yaz("app.py", "app = None\n")
        self._yaz("index.php", "<?php")
        self.assertEqual(detect.detect(self.kok).kind, "python")

    def test_describe(self):
        self._yaz("manage.py", "")
        self.assertEqual(detect.describe(detect.detect(self.kok)), "Django")


if __name__ == "__main__":
    unittest.main()
