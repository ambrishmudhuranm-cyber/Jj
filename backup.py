import shutil
import sqlite3
import os
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("TALENT_FINDER_DATABASE", str(ROOT / "talent_finder.db"))).resolve()
BACKUPS = ROOT / "backups"


def backup():
    BACKUPS.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = BACKUPS / f"talent_finder_{stamp}.db"
    source = sqlite3.connect(DATABASE)
    target = sqlite3.connect(destination)
    source.backup(target)
    target.close()
    source.close()
    print(destination)


if __name__ == "__main__":
    backup()
