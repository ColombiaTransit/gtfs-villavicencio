"""Draw the lines from the street lists in sources/itineraries.txt over the roads of OpenStreetMap.

Writes build/work/lines.json: pattern -> line, metres and seconds, and build/work/skipped.csv: streets that were left out.
Needs gcc. The search itself is in route.c.
"""
import csv
import json
import re
import subprocess
import sys
from array import array
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from roadnet import RoadNet, haversine, norm

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "build/work"
OFF, SKIP = 2.0, 1500.0  # driving on another street, leaving out a street (metres)
KIND = {"K": "carrera", "C": "calle", "T": "transversal", "D": "diagonal"}
ALIAS = {"A40": ["avenida 40", "salida a avenida 40"], "VAC": ["via villavicencio - acacias", "carrera 48", "65"],
         "VPL": ["carrera 22", "via villavicencio - puerto lopez", "antigua via a puerto lopez", "40", "via alto pompeya - pachaquiaro - puerto lopez"],
         "AV": ["anillo vial", "calle 1"], "C1": ["calle 1", "anillo vial"], "K1": ["carrera 1", "anillo vial"], "LLANO": ["avenida del llano"],
         "MARACOS": ["avenida los maracos"], "GANADERO": ["calle 21 sur", "calle 35"],
         "C35": ["calle 35", "avenida catama"], "T29": ["transversal 29", "avenida alfonso lopez"], "K35a": ["carrera 35a", "transversal 35a"],
         "K7a": ["carrera 7a", "carrera 7"], "K20e": ["carrera 20e"], "C37e": ["calle 37e"], "K37c": ["calle 37c"], "C15": ["calle 15", "avenida 15", "diagonal 15", "avenida los maracos"], "C24e": ["avenida los maracos", "calle 24"], "C22e": ["avenida los maracos", "calle 24"],
         "K29": ["carrera 29", "avenida 29", "avenida alfonso lopez"], "K19": ["carrera 19", "avenida 19"], "K36": ["carrera 36", "avenida carrera 36"]}


def names(token):
    if token in ALIAS:  # among them Carrera 20e and Calle 37e, where the e is a letter
        return ALIAS[token]
    m = re.fullmatch(r"([KCTD])(\d+)([a-d]*)([se]?)", token)
    base = f"{KIND[m[1]]} {m[2]}{m[3]}"
    # the decree leaves out "sur" and "este" now and then
    return [base, base + " sur", base + " este"]


def read(path):
    with (ROOT / path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def itineraries():
    for line in (ROOT / "sources/itineraries.txt").read_text(encoding="utf-8").splitlines():
        if line and line[0] != "#":
            route, way, *items = line.split()
            yield f"{route}_{way}", items


class Net:
    def __init__(self):
        R = self.R = RoadNet()
        inside = lambda c: not (c[1] < 4.045 and c[0] < -73.70) and not c[1] > 4.215  # leave out Acacías, Restrepo and Cumaral
        self.nodes = [n for n in R.coord if inside(R.coord[n])]
        self.index = {n: i for i, n in enumerate(self.nodes)}
        self.a, self.b, self.cost, self.way = array("i"), array("i"), array("f"), []
        for n in self.nodes:
            for m, c, w in R.adj.get(n, ()):
                if m in self.index and "vía bogotá" not in (R.ways[w].get("name") or "").lower():
                    self.a.append(self.index[n]), self.b.append(self.index[m]), self.cost.append(c), self.way.append(w)
        self.places = {r["key"]: r for r in read("sources/places.csv")}
        # terminals: a node that can be reached and left, so not on a dead part of the network
        out, back = self.reach(self.a, self.b), self.reach(self.b, self.a)
        self.good = [i for i in range(len(self.nodes)) if out[i] and back[i]]
        self.cache = {}

    def reach(self, a, b):
        nxt = {}
        for x, y in zip(a, b):
            nxt.setdefault(x, []).append(y)
        start = self.index[self.R.nearest((-73.6345, 4.1407), name="avenida 40")]
        seen, todo = bytearray(len(self.nodes)), [start]
        seen[start] = 1
        while todo:
            for y in nxt.get(todo.pop(), ()):
                if not seen[y]:
                    seen[y] = 1
                    todo.append(y)
        return seen

    def terminal(self, key):
        p = self.places[key]
        at = float(p["lon"]), float(p["lat"])
        return min(self.good, key=lambda i: haversine(self.R.coord[self.nodes[i]], at))

    def item(self, token):
        """(kind, edges on it, cost to touch it)"""
        if token not in self.cache:
            if token[0] == "@":
                p = self.places[token[1:]]
                at, r = (float(p["lon"]), float(p["lat"])), float(p["radius_m"])
                touch = array("f", (d / 4 if (d := haversine(self.R.coord[n], at)) <= r else -1 for n in self.nodes))
                self.cache[token] = 1, bytes(len(self.a)), touch
            else:
                ways = set().union(*(self.R.by_name.get(norm(x), set()) for x in names(token)))
                on = bytes(w in ways for w in self.way)
                self.cache[token] = (0, on, array("f", [-1]) * len(self.nodes)) if any(on) else None
        return self.cache[token]

    def search(self, pid, items):
        s, e = self.terminal(items[0][1:]), self.terminal(items[-1][1:])
        unknown = [t for t in items[1:-1] if self.item(t) is None]
        todo = [t for t in items[1:-1] if self.item(t)]
        data = [self.item(t) for t in todo]
        head = lambda *v: array("i", v).tobytes()
        stdin = b"".join([head(len(self.a), len(self.nodes), len(todo)), self.a.tobytes(), self.b.tobytes(), self.cost.tobytes(), *(d[1] for d in data), *(d[2].tobytes() for d in data),
                          head(*(d[0] for d in data)), array("f", (-1 if d[0] else SKIP for d in data)).tobytes(), head(s, e), array("f", [OFF]).tobytes()])
        run = subprocess.run([str(WORK / "route")], input=stdin, capture_output=True)
        if run.returncode:
            raise SystemExit(f"{pid}: no way found ({run.returncode})")
        steps = [tuple(map(int, x.split())) for x in run.stdout.decode().splitlines()]
        path, reached, skipped = [], [0] * (len(todo) + 1), []
        last = None
        for edge, k in steps:
            if last and k > last[1] and edge == last[0] and not data[k - 1][0]:
                skipped.append(todo[k - 1])
            if not last or edge != last[0]:
                path.append((edge, k))
            last = edge, k
        return path, todo, skipped, unknown


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    subprocess.run(["gcc", "-O3", "-o", str(WORK / "route"), str(ROOT / "scripts/route.c")], check=True)
    net, out, left = Net(), {}, []
    want = set(sys.argv[1:])
    todo = [(p, i) for p, i in itineraries() if not want or p in want or p.split("_")[0] in want]
    for _, items in todo:
        for t in items[1:-1]:
            net.item(t)
    with ThreadPoolExecutor(2) as pool:
        found = list(pool.map(lambda x: net.search(*x), todo))
    for (pid, items), (path, used, skipped, unknown) in zip(todo, found):
        R, line = net.R, [net.R.coord[net.nodes[net.a[path[0][0]]]]]
        km = offlist = 0
        for e, k in path:
            line.append(R.coord[net.nodes[net.b[e]]])
            d = haversine(line[-2], line[-1])
            km += d / 1000
            offlist += 0 if k and net.item(used[k - 1])[1][e] else d / 1000
        turns = sum(net.a[x[0]] == net.b[y[0]] and net.b[x[0]] == net.a[y[0]] for x, y in zip(path, path[1:]))
        out[pid] = dict(line=[(round(x, 6), round(y, 6)) for x, y in line], km=round(km, 2), ways=[net.way[e] for e, _ in path])
        left += [dict(pattern_id=pid, street=t, why="not in OpenStreetMap" if t in unknown else "no fit") for t in unknown + skipped]
        print(f"{pid:5} {km:5.1f} km, other streets {offlist:4.1f} km, turns {turns}, left out: {' '.join(skipped) or '-'}; unknown: {' '.join(unknown) or '-'}")
    old = json.loads((WORK / "lines.json").read_text()) if want and (WORK / "lines.json").exists() else {}
    (WORK / "lines.json").write_text(json.dumps(old | out))
    if not want:
        with (WORK / "skipped.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, ["pattern_id", "street", "why"], lineterminator="\n")
            w.writeheader(), w.writerows(left)


if __name__ == "__main__":
    main()
