"""obrix-serve — Python/PHP/Node/statik siteleri yerel ağda ve Tor'da yayınlar."""

from .util import APP, VERSION  # noqa: F401
from .site import Manager, Site  # noqa: F401

__all__ = ["Manager", "Site", "APP", "VERSION"]
__version__ = VERSION
