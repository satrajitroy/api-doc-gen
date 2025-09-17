# plugin_loader.py
from __future__ import annotations

import importlib
import json
import os
from typing import Any

import pandas as pd

from csv_store import CsvStorage
from memory_store import MemoryStorage
import settings as cfg


def load_storage_from_env() -> MemoryStorage | CsvStorage | Any:
    impl = cfg.PERSIST.lower()

    if impl == "mem":
        resource = cfg.RESOURCE
        id_col = cfg.ID
        seed_path = cfg.DATA
        df = None
        if seed_path:
            try:
                df = pd.read_csv(seed_path)
            except FileNotFoundError:
                df = None
        return MemoryStorage(resource=resource, id_col=id_col, df=df)

    if impl == "csv":
        path = cfg.DATA
        resource = cfg.RESOURCE
        id_col = cfg.ID
        return CsvStorage(path=path, resource=resource, id_col=id_col)

    # dynamic: "mypkg.module:factory"
    if ":" in impl:
        mod_name, factory = impl.split(":", 1)
        mod = importlib.import_module(mod_name)
        fn = getattr(mod, factory)
        return fn(**args)  # must return a Storage

    raise ValueError(f"Unknown STORAGE_IMPL={impl}")
