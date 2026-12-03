"""Vercel entry point.

Vercel's Python runtime looks for an ASGI object named ``app`` in this file.
Everything else lives in the ``app`` package one level up, so the project root
is added to the import path first.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.main import app  # noqa: E402,F401  (Vercel imports this object)
