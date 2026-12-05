"""Load the real pure-Python modules without importing the HA adapter."""

import importlib
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "print_cost_under_test"
if PACKAGE not in sys.modules:
    module = types.ModuleType(PACKAGE)
    module.__path__ = [str(ROOT / "custom_components" / "print_cost")]
    sys.modules[PACKAGE] = module
engine = importlib.import_module(f"{PACKAGE}.engine")
prices = importlib.import_module(f"{PACKAGE}.prices")
