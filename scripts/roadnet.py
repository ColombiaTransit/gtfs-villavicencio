"""
Road network of Villavicencio from raw/osm/roads.geojson.gz (OSM, ODbL):
a directed graph on OSM node ids that respects oneway and roundabouts,
plus lookups by street name for the itinerary resolver.
"""

from __future__ import annotations

import gzip
import heapq
import json
import math
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROADS = ROOT / "sources" / "osm" / "roads.geojson.gz"

# slower roads cost a bit more, so the router prefers what a bus would take
FACTOR = {"motorway": 1.0, "trunk": 1.0, "primary": 1.0, "secondary": 1.05, "tertiary": 1.1,
          "unclassified": 1.25, "residential": 1.3, "living_street": 2.0, "service": 3.0,
          "road": 1.5, "busway": 0.9}


def norm(text: str) -> str:
    """'Avenida Calle 22' -> 'calle 22', 'Cra. 5' -> 'carrera 5', accents dropped."""
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[.,]", " ", t)
    t = re.sub(r"\b(cra|cr|kra|kr|carerra|carrea)\b", "carrera", t)
    t = re.sub(r"\b(cll|cl)\b", "calle", t)
    t = re.sub(r"\b(av|avda)\b", "avenida", t)
    t = re.sub(r"\bavenida (calle|carrera)\b", r"\1", t)
    t = re.sub(r"\b(calle|carrera|diagonal|transversal) (\d+) ([a-z])\b", r"\1 \2\3", t)
    return re.sub(r"\s+", " ", t).strip()


def haversine(a, b) -> float:
    (lon1, lat1), (lon2, lat2) = a, b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371000 * math.asin(math.sqrt(h))


class RoadNet:
    def __init__(self, path: Path = ROADS):
        data = json.load(gzip.open(path))
        self.coord: dict[int, tuple[float, float]] = {}
        self.adj: dict[int, list[tuple[int, float, int]]] = defaultdict(list)   # node -> (next, cost, way)
        self.ways: dict[int, dict] = {}
        self.by_name: dict[str, set[int]] = defaultdict(set)                     # norm name -> way ids
        self.node_ways: dict[int, set[int]] = defaultdict(set)
        for f in data["features"]:
            p, wid = f["properties"], f["id"]
            nodes, coords = p["nodes"], f["geometry"]["coordinates"]
            if len(nodes) != len(coords):
                continue
            self.ways[wid] = p
            for n, c in zip(nodes, coords):
                self.coord[n] = tuple(c)
                self.node_ways[n].add(wid)
            for key in ("name", "ref"):
                if p.get(key):
                    for part in p[key].split(";"):
                        self.by_name[norm(part)].add(wid)
            hw = p.get("highway", "").replace("_link", "")
            if p.get("access") in ("no", "private") and p.get("bus") not in ("yes", "designated") \
                    and p.get("psv") not in ("yes", "designated"):
                continue
            ow = p.get("oneway")
            fwd = ow != "-1"
            bwd = ow in (None, "no", "-1") and p.get("junction") not in ("roundabout", "circular")
            if ow == "yes":
                bwd = False
            fac = FACTOR.get(hw, 1.5)
            for a, b in zip(nodes, nodes[1:]):
                d = haversine(self.coord[a], self.coord[b])
                if fwd:
                    self.adj[a].append((b, d * fac, wid))
                if bwd:
                    self.adj[b].append((a, d * fac, wid))

    # ---------- lookups ----------
    def names(self) -> list[str]:
        return sorted(self.by_name)

    def street_nodes(self, name: str) -> set[int]:
        out = set()
        for w in self.by_name.get(norm(name), ()):
            out.update(self.ways[w]["nodes"])
        return out

    def intersection(self, a: str, b: str, near=None) -> int | None:
        """Shared node of two streets; the one nearest to `near` (lon, lat) if several."""
        common = self.street_nodes(a) & self.street_nodes(b)
        common = [n for n in common if n in self.adj or any(n == m for m, *_ in self.adj.get(n, ()))]
        if not common:
            return None
        if near is None:
            return sorted(common)[0]
        return min(common, key=lambda n: haversine(self.coord[n], near))

    def nearest(self, lonlat, routable=True, name: str | None = None) -> int:
        """name '@roundabout': only nodes on a roundabout (not on a bridge above it)."""
        if name == "@roundabout":
            cand = {n for w, p in self.ways.items() if p.get("junction") in ("roundabout", "circular")
                    for n in p["nodes"]}
        else:
            cand = self.street_nodes(name) if name else self.coord.keys()
        best, bd = None, 1e18
        for n in cand:
            if routable and n not in self.adj:
                continue
            d = haversine(self.coord[n], lonlat)
            if d < bd:
                best, bd = n, d
        return best

    # ---------- routing ----------
    def route(self, src: int, dst: int) -> tuple[list[int], float]:
        """A* shortest path; returns node list and length in metres."""
        if src == dst:
            return [src], 0.0
        goal = self.coord[dst]
        dist = {src: 0.0}
        prev: dict[int, int] = {}
        pq = [(haversine(self.coord[src], goal), 0.0, src)]
        while pq:
            _, g, u = heapq.heappop(pq)
            if u == dst:
                break
            if g > dist.get(u, 1e18):
                continue
            for v, c, _ in self.adj.get(u, ()):
                ng = g + c
                if ng < dist.get(v, 1e18):
                    dist[v] = ng
                    prev[v] = u
                    heapq.heappush(pq, (ng + haversine(self.coord[v], goal), ng, v))
        if dst not in prev:
            raise ValueError(f"no route {src} -> {dst}")
        path = [dst]
        while path[-1] != src:
            path.append(prev[path[-1]])
        path.reverse()
        length = sum(haversine(self.coord[a], self.coord[b]) for a, b in zip(path, path[1:]))
        return path, length


def bearing(a, b) -> float:
    """Compass bearing (degrees) from lon/lat a to b."""
    (lon1, lat1), (lon2, lat2) = a, b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


# a traced line (Moovit) lies up to ~30 m beside the road: weigh the distance by
# road class, so a point next to the Troncal does not snap to a side street
SNAP_WEIGHT = {"motorway": 0.6, "trunk": 0.6, "primary": 0.7, "secondary": 0.8, "tertiary": 0.9,
               "unclassified": 1.1, "residential": 1.2, "living_street": 1.6, "service": 2.0}


def _nearest_directed(self, lonlat, brg: float, maxd: float = 60.0, maxangle: float = 60.0):
    """Node of the nearest drivable edge whose direction is within maxangle of brg
    (distance weighted by road class, SNAP_WEIGHT)."""
    lon0, lat0 = lonlat
    kx, ky = 111320 * math.cos(math.radians(lat0)), 110540
    best, bd = None, maxd
    for a, edges in self.adj.items():
        xa, ya = self.coord[a]
        if abs(xa - lon0) > 0.004 or abs(ya - lat0) > 0.004:
            continue
        for b, _, wid in edges:
            xb, yb = self.coord[b]
            hw = self.ways[wid].get("highway", "road").replace("_link", "")
            wgt = SNAP_WEIGHT.get(hw, 1.3)
            diff = abs((bearing((xa, ya), (xb, yb)) - brg + 180) % 360 - 180)
            if diff > maxangle:
                continue
            ax, ay, bx, by = (xa - lon0) * kx, (ya - lat0) * ky, (xb - lon0) * kx, (yb - lat0) * ky
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / L2))
            d = math.hypot(ax + t * dx, ay + t * dy) * wgt
            if d < bd:
                bd, best = d, (b if t > 0.5 else a)
    return best


RoadNet.nearest_directed = _nearest_directed
