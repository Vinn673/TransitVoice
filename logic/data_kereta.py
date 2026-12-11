import json
import re
from collections import deque
from pathlib import Path

FOLDER = Path(__file__).parent
KB = json.loads((FOLDER / "01_knowledge_base.json").read_text(encoding="utf-8"))
NETWORK = json.loads((FOLDER / "02_jaringan_kereta.json").read_text(encoding="utf-8"))

ABBREVIATIONS = {"bni", "hi", "mrt", "lrt", "krl", "tmii", "jis", "asean", "ui", "bca", "btn", "qris"}


def simple_spelling(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]", " ", text.lower())).strip()


def iter_lines():
    for j in NETWORK["jalur"]:
        yield j["moda"], j["stasiun"]
        for c in j.get("cabang", []):
            junction = next(s for s in j["stasiun"] if s["nama"] == c["dari"])
            yield j["moda"], [junction, *c["stasiun"]]
        for a, b in j.get("sambungan", []):
            station_a = next(s for s in j["stasiun"] if s["nama"] == a)
            station_b = next(s for s in j["stasiun"] if s["nama"] == b)
            yield j["moda"], [station_a, station_b]


GRAPH, STOPS_AT = {}, {}
for _mode, _order in iter_lines():
    _g = GRAPH.setdefault(_mode, {})
    for _s in _order:
        STOPS_AT[(_mode, _s["nama"])] = _s["berhenti"]
    for _a, _b in zip(_order, _order[1:]):
        _g.setdefault(_a["nama"], set()).add(_b["nama"])
        _g.setdefault(_b["nama"], set()).add(_a["nama"])


def count_stations(mode, board, alight):
    g = GRAPH.get(mode, {})
    origin = {board: None}
    queue = deque([board])
    while queue:
        x = queue.popleft()
        if x == alight:
            break
        for y in g.get(x, ()):
            if y not in origin:
                origin[y] = x
                queue.append(y)
    if alight not in origin:
        return None
    n, x = 0, alight
    while x != board:
        n += STOPS_AT[(mode, x)]
        x = origin[x]
    return n


ALIAS_MAP = {}
DISPLAY_NAMES = {}


def _add(name, alias=()):
    for n in [name, *alias]:
        ALIAS_MAP.setdefault(n, name)
        if not n.startswith("stasiun "):
            ALIAS_MAP.setdefault(f"stasiun {n}", name)


HUB = set(KB["hub"]["alias"])
for _n in KB["hub"]["alias"]:
    _add(_n)
for _mode, _order in iter_lines():
    for _s in _order:
        _map_name = simple_spelling(_s["nama_peta"])
        _alias = list(_s.get("alias", []))
        if not re.search(r"\d", _map_name):
            _alias.append(_map_name)
        _add(_s["nama"], _alias)
        if _s["nama"] not in DISPLAY_NAMES and _map_name == _s["nama"]:
            DISPLAY_NAMES[_s["nama"]] = _s["nama_peta"]


def display_name(name):
    if not name:
        return name
    if name in DISPLAY_NAMES:
        return DISPLAY_NAMES[name]
    words = name.split()
    return " ".join(k.upper() if k in ABBREVIATIONS else k.capitalize() for k in words)


ALIASES_BY_LENGTH = sorted(ALIAS_MAP, key=len, reverse=True)
