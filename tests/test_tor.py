"""Tor / .onion testleri.

Gerçek ağa çıkar ve tor'un bootstrap olmasını bekler; bu yüzden varsayılan
olarak ATLANIR. Çalıştırmak için:

    OBRIX_TEST_TOR=1 python3 -m unittest tests.test_tor -v
"""
from __future__ import annotations

import os
import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yardim  # noqa: E402

from obrixserve import tor  # noqa: E402
from obrixserve.site import Manager  # noqa: E402

AG_GEREKLI = os.environ.get("OBRIX_TEST_TOR") == "1"


@unittest.skipUnless(shutil.which("tor"), "tor kurulu değil")
@unittest.skipUnless(AG_GEREKLI, "ağ testi: OBRIX_TEST_TOR=1 ile açın")
class Onion(yardim.VeriDizini):
    def test_torrc_gecerli(self):
        Manager().add(yardim.ornek("statik"), name="t1", onion=True)
        ok, cikti = tor.verify()
        self.assertTrue(ok, cikti)

    def test_onion_adresi_olusr(self):
        m = Manager()
        s = m.add(yardim.ornek("statik"), name="t2", onion=True)
        st = s.start()
        try:
            self.assertTrue(st["running"])
            sonuc = m.set_onion("t2", True)
            self.assertTrue(sonuc["tor_running"])
            ad = tor.wait_address("t2", 120)
            self.assertIsNotNone(ad, "onion adresi oluşmadı")
            self.assertTrue(ad.endswith(".onion"))
            self.assertEqual(len(ad.split(".")[0]), 56)      # v3 adres
            dosya = util_dosya("t2")
            self.assertTrue(dosya.exists())
            self.assertEqual(dosya.read_text("utf-8").strip(), ad)
        finally:
            m.stop("t2")

    def test_onion_kapat(self):
        m = Manager()
        m.add(yardim.ornek("statik"), name="t3", onion=True)
        m.set_onion("t3", True)
        m.set_onion("t3", False)
        metin = tor.torrc_text()
        self.assertNotIn("hs/t3", metin)


def util_dosya(ad: str) -> Path:
    return tor.hs_dir(ad) / "hostname"


if __name__ == "__main__":
    unittest.main()
