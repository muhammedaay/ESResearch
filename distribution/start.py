"""Launched with isolated Python, without user site or PYTHONPATH."""
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / 'prototype'))
os.environ.update(ES_DESKTOP_PIPE="1", MPLBACKEND="Agg")
import desktop
desktop.main()
