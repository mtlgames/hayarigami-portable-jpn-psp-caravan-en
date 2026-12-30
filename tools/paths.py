"""The repo's fixed paths: the original dump and the built image."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROM = ROOT / "rom/Hayarigami_Portable_JPN_PSP-Caravan.iso"
BUILD = ROOT / "build/hayarigami_portable_en.iso"
