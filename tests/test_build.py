import csv
import math
import sys
import unittest
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_gtfs as b


def dist(a, c):
    return math.hypot((a[0] - c[0]) * 110600, (a[1] - c[1]) * 111030)


class FeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = b.build(date(2026, 12, 23))
        cls.stops = {s["stop_id"]: (float(s["stop_lat"]), float(s["stop_lon"])) for s in cls.t["stops"]}
        cls.lines, cls.patterns = defaultdict(list), defaultdict(list)
        for p in cls.t["shapes"]:
            cls.lines[p["shape_id"]].append((float(p["shape_dist_traveled"]), float(p["shape_pt_lat"]), float(p["shape_pt_lon"])))
        for r in b.read("patterns"):
            cls.patterns[r["pattern_id"]].append(r)
        with (ROOT / "sources/places.csv").open(encoding="utf-8", newline="") as f:
            cls.places = {r["key"]: r for r in csv.DictReader(f)}

    def test_all_routes_of_the_decree(self):
        self.assertEqual([r["route_short_name"] for r in self.t["routes"]], [str(i) for i in range(1, 59)])
        with (ROOT / "sources/routes.csv").open(encoding="utf-8", newline="") as f:
            buses = {r["route"]: int(r["buses"]) for r in csv.DictReader(f)}
        self.assertEqual(sum(buses.values()) - buses["9"] + 6, 739)  # the decree gives route 9 six buses

    def test_route_9_fits_the_resolution(self):
        km = (self.lines["9_0"][-1][0] + self.lines["9_1"][-1][0]) / 1000
        minutes = sum(int(self.patterns[p][-1]["run_seconds"]) for p in ("9_0", "9_1")) / 60
        self.assertAlmostEqual(km, 30.7, delta=2.5)
        self.assertAlmostEqual(minutes, 120, delta=5)
        f = next(f for f in self.t["frequencies"] if f["trip_id"] == "9_0-weekday")
        self.assertEqual((f["start_time"], f["end_time"], f["headway_secs"]), ("05:05:00", "20:00:00", 18 * 60))

    def test_lines_pass_their_places(self):
        with (ROOT / "sources/itineraries.txt").open(encoding="utf-8") as f:
            rows = [x.split() for x in f if x.strip() and x[0] != "#"]
        self.assertEqual(len(rows), 116)
        for route, way, *items in rows:
            line, start = self.lines[f"{route}_{way}"], 0
            for key in (i[1:] for i in items if i[0] == "@"):
                p = self.places[key]
                at, radius = (float(p["lat"]), float(p["lon"])), max(float(p["radius_m"]), 400) + 5
                start = next((k for k in range(start, len(line)) if dist(line[k][1:], at) <= radius), None)
                self.assertIsNotNone(start, (route, way, key))

    def test_distances(self):
        for pid, line in self.lines.items():
            for p, q in zip(line, line[1:]):
                self.assertLess(abs(dist(p[1:], q[1:]) - (q[0] - p[0])), 6, pid)
            stops = [float(s["shape_dist_traveled"]) for s in self.patterns[pid]]
            self.assertEqual((stops[0], stops[-1]), (0, line[-1][0]), pid)
            for x, y in zip(stops, stops[1:]):
                self.assertTrue(120 < y - x < 1700, (pid, y - x))

    def test_stops_lie_beside_their_line(self):
        for pid, stops in self.patterns.items():
            line = self.lines[pid]
            for s in stops:
                d = float(s["shape_dist_traveled"])
                i = next((k for k, p in enumerate(line) if p[0] >= d), len(line) - 1)
                p, q = line[max(0, i - 1)], line[i]
                f = (d - p[0]) / (q[0] - p[0]) if q[0] > p[0] else 0
                at = (p[1] + (q[1] - p[1]) * f, p[2] + (q[2] - p[2]) * f)
                self.assertLess(dist(at, self.stops[s["stop_id"]]), 65 if s in (stops[0], stops[-1]) else 35, (pid, s["stop_id"]))

    def test_directions_belong_together(self):
        for i in range(1, 59):
            out, back = self.lines[f"{i}_0"], self.lines[f"{i}_1"]
            self.assertLess(dist(out[-1][1:], back[0][1:]), 100, i)
            self.assertLess(dist(out[0][1:], back[-1][1:]), 100, i)
            self.assertLess(max(out[-1][0], back[-1][0]) / min(out[-1][0], back[-1][0]), 1.5, i)

    def test_speeds_are_plausible(self):
        for pid, stops in self.patterns.items():
            speed = self.lines[pid][-1][0] / int(stops[-1]["run_seconds"]) * 3.6
            self.assertTrue(15.5 < speed < 26, (pid, speed))
            times = [int(s["run_seconds"]) for s in stops]
            self.assertEqual(times, sorted(set(times)), pid)

    def test_names(self):
        for s in self.t["stops"]:
            self.assertNotRegex(s["stop_name"], r"(?i)^\s*$|\s{2}|[-,]$|(?-i:[A-ZÑ]{9,})")
        self.assertTrue(all(t["trip_headsign"] for t in self.t["trips"]))

    def test_calendar_and_headways(self):
        self.assertEqual(Counter(f["trip_id"] for f in self.t["frequencies"]), Counter(t["trip_id"] for t in self.t["trips"]))
        for f in self.t["frequencies"]:
            self.assertTrue(5 * 60 <= f["headway_secs"] <= 180 * 60, f)
        self.assertEqual({r["date"] for r in self.t["calendar_dates"] if r["exception_type"] == 1}, {"20261225", "20270101", "20270111", "20270322"})
        self.assertEqual({s["stop_id"] for s in self.t["stop_times"]}, set(self.stops))

    def test_fares(self):
        price = {p["fare_product_id"]: p["amount"] for p in self.t["fare_products"]}
        rules = {(r["from_area_id"], r["to_area_id"], r["from_timeframe_group_id"]): price[r["fare_product_id"]] for r in self.t["fare_leg_rules"]}
        self.assertEqual((rules["urbana", "urbana", "normal"], rules["urbana", "urbana", "recargo"], rules["pompeya", "urbana", "normal"]), ("3300.00", "3400.00", "11300.00"))
        self.assertEqual({r["area_id"] for r in self.t["stop_areas"]}, {a["area_id"] for a in self.t["areas"]})


if __name__ == "__main__":
    unittest.main()
