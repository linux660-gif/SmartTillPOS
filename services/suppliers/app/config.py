import os
from pathlib import Path

from dotenv import dotenv_values

SERVICE_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = SERVICE_DIR / ".env"


def setting(name: str) -> str:
    value = os.environ.get(name)
    if value is None:
        # Credentials can contain literal dollar signs and braces.
        value = dotenv_values(ENV_FILE, interpolate=False, encoding="utf-8-sig").get(name)
    if not value or not value.strip():
        raise RuntimeError(f"Missing required suppliers setting: {name}")
    return value.strip()
