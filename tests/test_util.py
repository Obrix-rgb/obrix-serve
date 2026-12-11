"""Yardımcı fonksiyon testleri (ağ gerektirmez)."""
from __future__ import annotations

import socket
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yardim  # noqa: E402

from obrixserve import detect, util  # noqa: E402
from obrixserve.site import _slug  # noqa: E402


class Yardimcilar(yardim.VeriDizini):
    def test_slug(self):
        self.assertEqual(_slug("Statik Örnek"), "statik-ornek")
        self.assertEqual(_slug("  A/B  C "), "a-b-c")
        self.assertEqual(_slug("ığüşöç"), "igusoc")

    def test_port_secimi(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        dolu = s.getsockname()[1]
        try:
            yeni = util.pick_port(dolu, "127.0.0.1")
            self.assertNotEqual(yeni, dolu)
            self.assertTrue(8000 <= yeni <= 8999)
        finally:
            s.close()

    def test_port_free_open(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
        self.assertFalse(util.port_free(p, "127.0.0.1"))
        s.close()
        self.assertTrue(util.port_free(p, "127.0.0.1"))

    def test_human_uptime(self):
        self.assertEqual(util.human_uptime(5), "5sn")
        self.assertEqual(util.human_uptime(65), "1dk 5sn")
        self.assertEqual(util.human_uptime(3700), "1s 1dk")
        self.assertEqual(util.human_uptime(90000), "1g 1s")

    def test_tail(self):
        p = Path(self._tmp.name) / "x.log"
        p.write_text("\n".join(f"satir{i}" for i in range(1, 101)), "utf-8")
        t = util.tail(p, 3)
        self.assertEqual(t.splitlines(), ["satir98", "satir99", "satir100"])
        self.assertEqual(util.tail(Path(self._tmp.name) / "yok.log", 3), "")

    def test_lan_ip(self):
        ips = util.lan_ips()
        self.assertTrue(ips)
        self.assertTrue(all(isinstance(i, str) for i in ips))

    def test_json_gidis_donus(self):
        p = Path(self._tmp.name) / "a.json"
        util.write_json(p, {"a": "şğü"})
        self.assertEqual(util.read_json(p)["a"], "şğü")
        self.assertEqual(util.read_json(Path(self._tmp.name) / "yok.json"), {})

    def test_tor_torrc_icerigi(self):
        from obrixserve import tor
        util.write_json(util.state_file(), {
            "sites": {
                "a": {"name": "a", "path": "/tmp", "onion": True, "port": 8001},
                "b": {"name": "b", "path": "/tmp", "onion": False, "port": 8002},
                "c": {"name": "c", "path": "/tmp", "onion": True, "port": 0},
            }
        })
        metin = tor.torrc_text()
        self.assertIn("HiddenServicePort 80 127.0.0.1:8001", metin)
        self.assertNotIn("8002", metin)          # onion kapalı
        self.assertEqual(metin.count("HiddenServiceDir"), 1)   # portsuz site atlanır
        self.assertIn("SocksPort 0", metin)

    def test_runner_probe_dosyasi_var(self):
        self.assertTrue(Path(detect.RUNNER).is_file())

    def test_bilinmeyen_komut(self):
        from obrixserve.cli import main
        with self.assertRaises(SystemExit) as e:
            main(["boyle-bir-komut"])
        self.assertEqual(e.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
