import shutil
import sys
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("TALENT_FINDER_DATABASE", str(ROOT / "talent_finder.db"))).resolve()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python restore.py <backup.db>")
    source = Path(sys.argv[1]).resolve()
    if not source.is_file():
        raise SystemExit("Backup not found")
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, DATABASE)
    print("Restored", DATABASE)
