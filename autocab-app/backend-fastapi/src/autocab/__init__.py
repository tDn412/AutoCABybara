"""autocab: API (FastAPI) and background worker (Hatchet) of an AIOps platform app."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("autocab")
except PackageNotFoundError:  # running from a source tree without install
    __version__ = "0.0.0"

__all__ = ["__version__"]
