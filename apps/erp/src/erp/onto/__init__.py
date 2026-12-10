from __future__ import annotations

from .registry import Registry, load

REGISTRY: Registry = load()

__all__ = ["REGISTRY", "Registry", "load"]
