# settings.py
from __future__ import annotations
import os, pathlib, re
from dotenv import load_dotenv

ENV_PATH = pathlib.Path(".env")

load_dotenv(dotenv_path=".env", override=False)

def _get(name: str, default: str | None = None) -> str:
    val = os.getenv(name)
    return val if val is not None else (default if default is not None else "")

def _get_int(name: str, default: int) -> int:
    try: return int(os.getenv(name, str(default)))
    except ValueError: return default

def _get_bool(name: str, default: bool) -> bool:
    return os.getenv(name, "").lower() in {"1","true","yes","on"} if os.getenv(name) is not None else default

HOST     = _get("HOST", "0.0.0.0")
PORT     = _get_int("PORT", 8080)
DEBUG    = _get_bool("DEBUG", False)
STORAGE  = _get("STORAGE", "./data")
TITLE    = _get("TITLE", "API Doc Gen")
VERSION  = _get("VERSION", "0.1.0.0")
URL      = _get("URL", "http://localhost:8080")
RESOURCE = _get("RESOURCE", "item")
ID       = _get("id","id")
DATA     = _get("DATA","data.csv")
PERSIST  = _get("PERSIST","mem")
