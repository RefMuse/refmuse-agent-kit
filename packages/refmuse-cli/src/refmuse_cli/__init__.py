"""RefMuse public zero-dependency Python CLI package."""

from .client import RefMuseClient, VALID_VERTICALS, VERSION

__all__ = ["RefMuseClient", "VALID_VERTICALS", "VERSION"]
__version__ = VERSION
