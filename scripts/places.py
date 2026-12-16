"""Map mode: place the current edition's stories by town (spec.md section 14)."""

import math
import re
from datetime import datetime

import brewdb
import history
import ingest

# ponytail: fixed list of larger and brewery towns, approximate centers. Add a line for a missing town.
# "Hope" is left out: it matches ordinary headline words.
TOWNS = {
    "Arkadelphia": (34.12, -93.05), "Batesville": (35.77, -91.64), "Bella Vista": (36.48, -94.27),
    "Benton": (34.56, -92.59), "Bentonville": (36.37, -94.21), "Berryville": (36.36, -93.57),
    "Blytheville": (35.93, -89.92), "Bryant": (34.60, -92.49), "Cabot": (34.97, -92.02),
    "Camden": (33.58, -92.83), "Centerton": (36.36, -94.29), "Clarksville": (35.47, -93.47),
    "Conway": (35.09, -92.44), "Crossett": (33.13, -91.96), "DeWitt": (34.29, -91.34),
    "Dumas": (33.89, -91.49), "El Dorado": (33.21, -92.67), "Eureka Springs": (36.40, -93.74),
    "Fairfield Bay": (35.59, -92.28), "Farmington": (36.04, -94.25), "Fayetteville": (36.06, -94.16),
    "Forrest City": (35.01, -90.79), "Fort Smith": (35.39, -94.40), "Greenwood": (35.22, -94.26),
    "Harrison": (36.23, -93.11), "Heber Springs": (35.49, -92.03), "Helena": (34.53, -90.59),
    "Hot Springs": (34.50, -93.06), "Jacksonville": (34.87, -92.11), "Jasper": (36.01, -93.19),
    "Jonesboro": (35.84, -90.70), "Little Rock": (34.75, -92.29), "Lowell": (36.26, -94.13),
    "Magnolia": (33.27, -93.24), "Malvern": (34.36, -92.81), "Marion": (35.21, -90.20),
    "Maumelle": (34.87, -92.40), "Mena": (34.59, -94.24), "Monticello": (33.63, -91.79),
    "Morrilton": (35.15, -92.74), "Mountain Home": (36.34, -92.39), "Mountain View": (35.87, -92.12),
    "Newport": (35.60, -91.28), "North Little Rock": (34.77, -92.27), "Osceola": (35.71, -89.97),
    "Ozark": (35.49, -93.83), "Paragould": (36.06, -90.50), "Paris": (35.29, -93.73),
    "Pea Ridge": (36.45, -94.12), "Pine Bluff": (34.23, -92.00), "Pocahontas": (36.26, -90.97),
    "Prairie Grove": (35.98, -94.32), "Rogers": (36.33, -94.12), "Russellville": (35.28, -93.13),
    "Searcy": (35.25, -91.74), "Sherwood": (34.82, -92.22), "Siloam Springs": (36.19, -94.54),
    "Springdale": (36.19, -94.13), "Stuttgart": (34.50, -91.55), "Texarkana": (33.44, -94.04),
    "Van Buren": (35.44, -94.35), "West Memphis": (35.15, -90.18), "Wynne": (35.22, -90.79),
}

# Coordinates for permit towns only. Kept out of headline matching (Scranton PA, people named Gentry).
PERMIT_TOWNS = {
    "Amity": (34.27, -93.46), "Big Flat": (36.01, -92.40), "Bonnerdale": (34.39, -93.38),
    "Elkins": (36.00, -94.01), "Gentry": (36.27, -94.48), "Gravette": (36.42, -94.45),
    "Norfork": (36.21, -92.29), "Scranton": (35.36, -93.54),
}

# Longest first, so "North Little Rock" wins over "Little Rock". "Benton County" is not Benton.
PATTERN = re.compile(
    r"\b(" + "|".join(map(re.escape, sorted(TOWNS, key=len, reverse=True))) + r")\b(?!\s+(?:County|Co\.))(?!(?<=Ozark)\s+(?:Beer|Mountains?|National))"
)

# Schematic state border, clockwise from the northwest corner.
BORDER = [(36.50, -94.62), (36.50, -90.15), (36.25, -90.07), (36.00, -90.37), (36.00, -89.73),
          (35.60, -89.90), (35.15, -90.10), (34.80, -90.45), (34.30, -90.75), (33.75, -91.10),
          (33.01, -91.17), (33.02, -94.04), (33.55, -94.04), (33.64, -94.48), (35.40, -94.43)]


def match(headline, excerpt="", outlet=None):
    found = PATTERN.findall(headline)
    if not found:
        found = PATTERN.findall(excerpt.replace(outlet, "") if outlet else excerpt)
    return sorted(set(found))


def point(lat, lon):
    return round((lon + 94.75) * 100 * math.cos(math.radians(34.8)), 1), round((36.62 - lat) * 100, 1)


def breweries(root):
    """Active permitted breweries by town from the brewery database, and the permit list's month."""
    month, rows = brewdb.active(root)
    if not month:
        return {}, None
    known = {name.lower(): name for name in TOWNS | PERMIT_TOWNS}
    towns = {}
    for row in rows:
        towns.setdefault(known.get(row["city"].lower()), []).append(row)
    return towns, f"{datetime.strptime(month, '%Y-%m'):%B %Y}"


def view(root):
    try:
        payload = ingest.FrontpagePayload.model_validate_json((root / "data/frontpage.json").read_bytes())
    except (OSError, ValueError):
        return dict(error="No readable edition yet.")
    corrections = history.corrections(root)
    stories = [payload.top_lead] + [s for _, items in payload.columns for s in items]
    towns, unplaced = {}, []
    for s in stories:
        headline = "Corrected · " + corrections[s.id] if s.id in corrections else s.headline
        item = dict(story=s, headline=headline, date=ingest.dated(s, payload.generated_at))
        names = match(headline, s.excerpt, s.outlet)
        for name in names:
            towns.setdefault(name, []).append(item)
        if not names:
            unplaced.append(item)
    permits, month = breweries(root)
    off_map = len(permits.pop(None, []))
    places = []
    for name in sorted(towns.keys() | permits.keys()):
        items, rows = towns.get(name, []), permits.get(name, [])
        x, y = point(*(TOWNS | PERMIT_TOWNS)[name])
        places.append(dict(name=name, slug=name.lower().replace(" ", "-"), x=x, y=y,
                           r=round(7 + 3 * math.sqrt(max(len(items), 1) - 1), 1),
                           ring=round(5 + 2.5 * math.sqrt(len(rows)), 1), items=items, breweries=rows))
    return dict(places=places, unplaced=unplaced, month=month, off_map=off_map,
                border=" ".join(f"{x},{y}" for x, y in (point(*c) for c in BORDER)))
