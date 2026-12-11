"""Yönetici + site testleri: gerçek süreç başlatır, HTTP ile doğrular."""
from __future__ import annotations

import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yardim  # noqa: E402

from obrixserve import util  # noqa: E402
from obrixserve.site import Manager, _save_site  # noqa: E402


class Yonetici(yardim.VeriDizini):
    def test_ekle_ve_kalici_kayit(self):
        m = Manager()
        s = m.add(yardim.ornek("statik"), name="Statik Örnek")
        self.assertEqual(s.name, "statik-ornek")     # slug + Türkçe karakter
        m2 = Manager()                               # yeniden okuma
        self.assertIn("statik-ornek", m2.names())

    def test_ayni_ad_iki_kez_eklenemez(self):
        m = Manager()
        m.add(yardim.ornek("statik"), name="a")
        with self.assertRaises(ValueError):
            m.add(yardim.ornek("statik"), name="a")

    def test_olmayan_klasor(self):
        with self.assertRaises(FileNotFoundError):
            Manager().add("/boyle/bir/yer/yok")

    def test_baslat_durdur_statik(self):
        m = Manager()
        s = m.add(yardim.ornek("statik"), name="s1")
        st = s.start()
        try:
            self.assertTrue(st["running"], st)
            self.assertTrue(st["ready"], st)
            self.assertTrue(8000 <= st["port"] <= 8999, st["port"])
            kod, govde = yardim.getir(f"http://127.0.0.1:{st['port']}/")
            self.assertEqual(kod, 200)
            self.assertIn("obrix-serve", govde)
            self.assertTrue(m.start("s1")["already"])   # ikinci start
        finally:
            son = m.stop("s1")
        self.assertFalse(son["running"])
        self.assertFalse(util.port_open(son["port"]))

    def test_wsgi_sitesi(self):
        m = Manager()
        s = m.add(yardim.ornek("wsgi"), name="w1")
        st = s.start()
        try:
            _kod, govde = yardim.getir(f"http://127.0.0.1:{st['port']}/saglik")
            self.assertEqual(govde.strip(), "ok")
        finally:
            m.stop("w1")

    @unittest.skipUnless(shutil.which("php"), "php yok")
    def test_php_sitesi(self):
        m = Manager()
        s = m.add(yardim.ornek("php"), name="p1")
        st = s.start()
        try:
            kod, govde = yardim.getir(f"http://127.0.0.1:{st['port']}/")
            self.assertEqual(kod, 200)
            self.assertIn("PHP", govde)
        finally:
            m.stop("p1")

    def test_port_cakismasi_yeni_port_secer(self):
        m = Manager()
        a = m.add(yardim.ornek("statik"), name="a")
        b = m.add(yardim.ornek("statik"), name="b")
        sa = a.start()
        try:
            b.port = sa["port"]          # aynı portu zorla
            _save_site(b)
            b2 = Manager().get("b")
            sb = b2.start()
            try:
                self.assertNotEqual(sa["port"], sb["port"])
                self.assertTrue(sb["running"])
            finally:
                b2.stop()
        finally:
            m.stop("a")

    def test_log_dosyasi_olusur(self):
        m = Manager()
        s = m.add(yardim.ornek("statik"), name="loglu")
        s.start()
        try:
            time.sleep(0.5)
            self.assertTrue(s.log_file().exists())
            self.assertIn("Statik sunucu", s.log_file().read_text("utf-8"))
        finally:
            m.stop("loglu")

    def test_sil(self):
        m = Manager()
        s = m.add(yardim.ornek("statik"), name="silinecek")
        s.start()
        port = s.port
        m.remove("silinecek")
        self.assertNotIn("silinecek", Manager().names())
        self.assertFalse(util.port_open(port))

    def test_elle_komut(self):
        m = Manager()
        s = m.add(yardim.ornek("statik"), name="elle",
                  command="python3 -m http.server {port} --bind {host} --directory {path}")
        st = s.start()
        try:
            kod, _govde = yardim.getir(f"http://127.0.0.1:{st['port']}/")
            self.assertEqual(kod, 200)
        finally:
            m.stop("elle")

    def test_kapali_site_durumu(self):
        m = Manager()
        s = m.add(yardim.ornek("statik"), name="kapali")
        st = s.status()
        self.assertFalse(st["running"])
        self.assertIsNone(st["pid"])

    def test_onion_bayragi_kaydedilir(self):
        m = Manager()
        s = m.add(yardim.ornek("statik"), name="onionlu", onion=True)
        self.assertTrue(Manager().get("onionlu").onion)
        self.assertIsNone(s.status()["onion"])   # site çalışmadan adres yok

    def test_yalniz_yerel_bind(self):
        m = Manager()
        s = m.add(yardim.ornek("statik"), name="yerel", lan=False)
        self.assertEqual(s.host, "127.0.0.1")
        st = s.start()
        try:
            self.assertEqual(st["lan"], [])
        finally:
            m.stop("yerel")


if __name__ == "__main__":
    unittest.main()
