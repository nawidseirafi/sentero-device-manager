from __future__ import annotations

import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"


class Settings:
    host: str = os.getenv("SENTERO_DEVICE_MANAGER_HOST", "127.0.0.1")
    port: int = int(os.getenv("SENTERO_DEVICE_MANAGER_PORT", "8090"))
    database_url: str = os.getenv(
        "SENTERO_DEVICE_MANAGER_DATABASE_URL",
        f"sqlite:///{DATA_DIR / 'sentero-devices.sqlite'}",
    )
    backup_dir: Path = Path(os.getenv("SENTERO_DEVICE_MANAGER_BACKUP_DIR", str(BASE_DIR / "backups")))


settings = Settings()

