"""Dependency-free ML errors, importable from the lean API image (no torch/pandas installed)."""

from __future__ import annotations


class NoProductionModel(RuntimeError):
    pass
