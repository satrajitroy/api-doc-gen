# plugin_loader.py
from __future__ import annotations

import importlib
import json
import os
from typing import Any

import pandas as pd

from csv_store import CsvStorage
from memory_store import MemoryStorage
from storage import Storage


def load_storage_from_env() -> MemoryStorage | CsvStorage | Any:
    impl = os.getenv("STORAGE_IMPL", "mem").lower()
    args = json.loads(os.getenv("STORAGE_ARGS", "{}"))

    if impl == "mem":
        resource = args.get("resource", os.getenv("RESOURCE", "items"))
        id_col = args.get("id_col", os.getenv("ID_COL", "id"))
        # optional seed: CSV path
        seed_path = args.get("seed_csv") or os.getenv("DATA_PATH")
        df = None
        if seed_path:
            try:
                df = pd.read_csv(seed_path)
            except FileNotFoundError:
                df = None
        return MemoryStorage(resource=resource, id_col=id_col, df=df)

    if impl == "csv":
        path = args.get("path") or os.getenv("DATA_PATH", "data.csv")
        resource = args.get("resource", os.getenv("RESOURCE", "items"))
        id_col = args.get("id_col", os.getenv("ID_COL", "id"))
        return CsvStorage(path=path, resource=resource, id_col=id_col)

    # dynamic: "mypkg.module:factory"
    if ":" in impl:
        mod_name, factory = impl.split(":", 1)
        mod = importlib.import_module(mod_name)
        fn = getattr(mod, factory)
        return fn(**args)  # must return a Storage

    raise ValueError(f"Unknown STORAGE_IMPL={impl}")
