"""Locate Studio assets in a source checkout or an installed wheel."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / 'examples' / 'signal-below.json').is_file():
    ROOT = ROOT / 'streaksnes_assets'
