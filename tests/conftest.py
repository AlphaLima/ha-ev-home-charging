"""Lädt die reinen Module (calc, tracker) ohne Home Assistant.

Das Paket custom_components.ev_home_charging importiert in __init__ Home Assistant; die
Tests brauchen das nicht. Darum wird das Verzeichnis als eigenes Paket "hl"
eingehängt (relative Importe funktionieren trotzdem).
"""
from pathlib import Path
import sys
import types

_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "ev_home_charging"
pkg = types.ModuleType("hl")
pkg.__path__ = [str(_DIR)]
sys.modules["hl"] = pkg
