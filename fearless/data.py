"""Champion list (Riot Data Dragon), CSV pool import/export and series save files."""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .models import ROLES, TIERS, Player, Series, Team

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CHAMPIONS_FILE = DATA_DIR / "champions.json"
DDRAGON = "https://ddragon.leagueoflegends.com"


@dataclass(frozen=True)
class Champion:
    id: str  # Data Dragon id, e.g. "MonkeyKing"
    name: str  # display name, e.g. "Wukong"


class ChampionDB:
    def __init__(self, version: str, champions: list[Champion]):
        self.version = version
        self.by_id = {c.id: c for c in champions}
        self._lookup: dict[str, str] = {}
        for c in champions:
            self._lookup[_norm(c.id)] = c.id
            self._lookup[_norm(c.name)] = c.id
            # "Nunu & Willump" -> "nunu", "Renata Glasc" -> "renata"
            first = c.name.split(" ")[0]
            self._lookup.setdefault(_norm(first), c.id)

    def __len__(self) -> int:
        return len(self.by_id)

    def ids(self) -> set[str]:
        return set(self.by_id)

    def resolve(self, text: str) -> str | None:
        """Map user input ("kai'sa", "KaiSa", "wukong") to a champion id, or None."""
        return self._lookup.get(_norm(text))

    def name(self, champ_id: str) -> str:
        c = self.by_id.get(champ_id)
        return c.name if c else champ_id

    def icon_url(self, champ_id: str) -> str:
        return f"{DDRAGON}/cdn/{self.version}/img/champion/{champ_id}.png"

    def sorted_ids(self) -> list[str]:
        return sorted(self.by_id, key=lambda i: self.by_id[i].name)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def load_champions(path: Path = CHAMPIONS_FILE) -> ChampionDB:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return ChampionDB(raw["version"], [Champion(c["id"], c["name"]) for c in raw["champions"]])


def fetch_champions(path: Path = CHAMPIONS_FILE, timeout: float = 20.0) -> ChampionDB:
    """Download the latest champion list from Data Dragon and save it next to the app."""
    import requests

    version = requests.get(f"{DDRAGON}/api/versions.json", timeout=timeout).json()[0]
    data = requests.get(f"{DDRAGON}/cdn/{version}/data/en_US/champion.json", timeout=timeout).json()["data"]
    champions = sorted(({"id": c["id"], "name": c["name"]} for c in data.values()), key=lambda c: c["name"])
    Path(path).write_text(json.dumps({"version": version, "champions": champions}, indent=1), encoding="utf-8")
    return load_champions(path)


# --------------------------------------------------------------------------- CSV pools

CSV_COLUMNS = ["team", "player", "role", "champion", "tier"]


class PoolImportError(ValueError):
    """Raised when a pool CSV cannot be read. Message lists every bad row."""


def read_pools_csv(text: str, db: ChampionDB) -> list[Team]:
    """Read champion pools. Columns: team, player, role, champion, tier (tier optional).

    One row per (player, champion). Player order follows first appearance.
    """
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if reader.fieldnames is None:
        raise PoolImportError("The file is empty.")
    fields = [f.strip().lower() for f in reader.fieldnames]
    missing = [c for c in ("team", "player", "role", "champion") if c not in fields]
    if missing:
        raise PoolImportError(f"Missing column(s): {', '.join(missing)}. Expected: {', '.join(CSV_COLUMNS)}.")

    teams: dict[str, dict[str, Player]] = {}
    errors: list[str] = []
    for line_no, row in enumerate(reader, start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if not any(row.values()):
            continue
        team, player, role, champ_text = row["team"], row["player"], row["role"], row["champion"]
        tier = (row.get("tier") or "main").lower()
        if not (team and player and champ_text):
            errors.append(f"line {line_no}: team, player and champion are required.")
            continue
        role_fixed = next((r for r in ROLES if r.lower() == role.lower()), None)
        if role_fixed is None:
            errors.append(f"line {line_no}: unknown role {role!r} (use {', '.join(ROLES)}).")
            continue
        if tier not in TIERS:
            errors.append(f"line {line_no}: unknown tier {tier!r} (use {', '.join(TIERS)}).")
            continue
        champ = db.resolve(champ_text)
        if champ is None:
            errors.append(f"line {line_no}: unknown champion {champ_text!r}.")
            continue
        players = teams.setdefault(team, {})
        p = players.setdefault(player, Player(player, role_fixed))
        if p.role != role_fixed:
            errors.append(f"line {line_no}: {player} is listed as both {p.role} and {role_fixed}.")
            continue
        p.pool[champ] = tier
    if errors:
        raise PoolImportError("\n".join(errors))
    if len(teams) != 2:
        raise PoolImportError(f"Expected exactly 2 teams, found {len(teams)}: {', '.join(teams) or 'none'}.")
    return [Team(name, list(players.values())) for name, players in teams.items()]


def write_pools_csv(teams: list[Team]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for t in teams:
        for p in t.players:
            for champ, tier in p.pool.items():
                w.writerow([t.name, p.name, p.role, champ, tier])
    return buf.getvalue()


# --------------------------------------------------------------------------- series files


def series_to_json(series: Series) -> str:
    return json.dumps(series.to_dict(), indent=2, ensure_ascii=False)


def series_from_json(text: str) -> Series:
    return Series.from_dict(json.loads(text))
