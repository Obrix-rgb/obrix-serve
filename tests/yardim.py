"""Ortak test altyapısı: depo kökünü sys.path'e ekler, geçici veri dizini kurar."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class VeriDizini(unittest.TestCase):
    """Her test kendi geçici OBRIX_SERVE_HOME'unu kullanır."""

    def setUp(self) -> None:
        self._eski = os.environ.get("OBRIX_SERVE_HOME")
        self._tmp = tempfile.TemporaryDirectory(prefix="obrix-test-")
        os.environ["OBRIX_SERVE_HOME"] = self._tmp.name

    def tearDown(self) -> None:
        from obrixserve import tor
        try:
            from obrixserve.site import Manager
            for s in Manager().all():
                if s.running():
                    s.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            if tor.running():
                tor.stop()
        except Exception:  # noqa: BLE001
            pass
        if self._eski is None:
            os.environ.pop("OBRIX_SERVE_HOME", None)
        else:
            os.environ["OBRIX_SERVE_HOME"] = self._eski
        self._tmp.cleanup()


def ornek(ad: str) -> Path:
    return ROOT / "examples" / ad


def getir(url: str, timeout: float = 8.0) -> tuple[int, str]:
    from urllib.error import HTTPError
    from urllib.request import urlopen
    try:
        with urlopen(url, timeout=timeout) as r:  # noqa: S310
            return r.status, r.read().decode("utf-8", "replace")
    except HTTPError as e:                        # 4xx/5xx de "cevap"tır
        return e.code, e.read().decode("utf-8", "replace")
