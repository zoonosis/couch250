"""Locate the shared ``common`` package in both installed and development trees."""

from __future__ import annotations

import os
import sys

_SOURCE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_INSTALLED_ROOT = "/usr/lib/couch250"

if os.path.isdir(os.path.join(_SOURCE_ROOT, "common")):
    LIB_DIR = _SOURCE_ROOT
elif os.path.isdir(os.path.join(_INSTALLED_ROOT, "common")):
    LIB_DIR = _INSTALLED_ROOT
else:
    LIB_DIR = _SOURCE_ROOT

if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

__all__ = ["LIB_DIR"]
