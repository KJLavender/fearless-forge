"""Download the latest champion list from Riot Data Dragon into data/champions.json.

Usage:  python scripts/update_champions.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fearless.data import fetch_champions  # noqa: E402

if __name__ == "__main__":
    db = fetch_champions()
    print(f"Saved {len(db)} champions from Data Dragon {db.version}.")
