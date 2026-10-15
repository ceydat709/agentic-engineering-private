"""Create (or reset) the local wedding-venue database.

The venues are fictional: invented names and numbers placed in real Manhattan
neighborhoods. Run `uv run seed.py` to restore the original 15 rows.
Set DB_PATH to use a separate copy (e.g. one per teammate or per eval run).
"""

import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.environ.get("DB_PATH", Path(__file__).parent / "venues.db"))

VENUES = [
    # name, neighborhood, venue_type, capacity, price_per_guest, setting, notes
    ("The Gilded Loft", "Tribeca", "loft", 180, 225, "indoor", "Exposed brick, freight elevator, in-house catering only"),
    ("Hudson Pier Pavilion", "Chelsea", "waterfront", 300, 260, "both", "Covered pier with river views, sunset ceremonies"),
    ("Juniper Rooftop", "Lower East Side", "rooftop", 120, 190, "outdoor", "Seasonal May to October, rain tent available"),
    ("The Astor Reading Room", "Midtown", "library", 150, 310, "indoor", "Wood-paneled hall, no open flames allowed"),
    ("Greenwich Garden House", "West Village", "garden", 90, 240, "both", "Courtyard garden with a glass conservatory"),
    ("Marbleworks Hall", "Flatiron", "ballroom", 400, 280, "indoor", "Grand ballroom, dance floor, valet parking"),
    ("Little Bleecker Chapel", "Greenwich Village", "chapel", 70, 120, "indoor", "Ceremony only, no reception space"),
    ("Skyline Terrace 54", "Midtown", "rooftop", 220, 295, "both", "54th floor, retractable glass roof"),
    ("The Foundry at Gansevoort", "Meatpacking District", "industrial", 250, 210, "indoor", "Converted foundry, bring your own caterer"),
    ("Riverside Boathouse", "Upper West Side", "waterfront", 160, 230, "both", "Lakeside lawn plus heated boathouse"),
    ("Carnegie Parlor", "Upper East Side", "townhouse", 80, 340, "indoor", "Restored 1890s townhouse, three floors"),
    ("Mercer Street Gallery", "SoHo", "gallery", 140, 200, "indoor", "White-wall gallery, rotating art installations"),
    ("Harlem Jazz Supper Club", "Harlem", "restaurant", 130, 165, "indoor", "Live band stage, full kitchen"),
    ("Battery Lighthouse Lawn", "Financial District", "waterfront", 200, 250, "outdoor", "Harbor views, ferry access, permits included"),
    ("Cloister Stone Court", "Washington Heights", "garden", 110, 180, "outdoor", "Walled stone courtyard, ceremonies before 6 pm"),
]


def seed(db_path: Path = DB_PATH) -> int:
    con = sqlite3.connect(db_path)
    with con:
        con.execute("DROP TABLE IF EXISTS venues")
        con.execute(
            """CREATE TABLE venues (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                neighborhood TEXT NOT NULL,
                venue_type TEXT NOT NULL,
                capacity INTEGER NOT NULL,
                price_per_guest INTEGER NOT NULL,
                setting TEXT NOT NULL CHECK (setting IN ('indoor', 'outdoor', 'both')),
                notes TEXT NOT NULL DEFAULT ''
            )"""
        )
        con.executemany(
            "INSERT INTO venues (name, neighborhood, venue_type, capacity, price_per_guest, setting, notes)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            VENUES,
        )
    count = con.execute("SELECT COUNT(*) FROM venues").fetchone()[0]
    con.close()
    return count


if __name__ == "__main__":
    print(f"Seeded {seed()} venues into {DB_PATH}")
