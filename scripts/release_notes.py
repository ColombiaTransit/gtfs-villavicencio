"""Check the built feed and print the release notes in Markdown."""
import csv
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/ColombiaTransit/gtfs-villavicencio"


def main(directory):
    notices = json.loads((directory / "validation/report.json").read_text())["notices"]
    count = lambda level: sum(n.get("totalNotices", 0) for n in notices if n.get("severity") == level)
    if count("ERROR"):
        raise SystemExit("Validator errors; refusing release")
    with zipfile.ZipFile(directory / "gtfs-villavicencio.zip") as z:
        rows = lambda name: list(csv.DictReader(io.StringIO(z.read(name + ".txt").decode())))
        routes, stops, info = rows("routes"), rows("stops"), rows("feed_info")[0]
    with (ROOT / "data/routes.csv").open(encoding="utf-8", newline="") as f:
        known = {r["route_id"]: r for r in csv.DictReader(f)}
    day = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"
    table = "\n".join(f"| {r['route_short_name']} | {r['route_long_name']} | {known[r['route_id']]['start']}-{known[r['route_id']]['end']} | {known[r['route_id']]['headway_min']} |" for r in routes)
    print(f"""GTFS feed for the city buses (*busetas*, transporte público colectivo) of Villavicencio and the villages around it. Unofficial: made by ColombiaTransit, not by the municipality or the companies.

**The routes and their streets are from a municipal decree of December 2022. The city is changing the network, so some routes may have stopped or changed. Stops, passing times and almost all headways are estimates.**

**Download:** {REPO}/releases/latest/download/gtfs-villavicencio.zip

Valid from {day(info['feed_start_date'])} to {day(info['feed_end_date'])}. {len(routes)} routes, {len(stops)} stops. MobilityData validator: errors 0, warnings {count('WARNING')}.

## Which routes run

- [Decreto 530 of 2022](https://appback.villavicencio.gov.co/download/1671) lists 58 routes, with the streets, the number of buses and the hours. This feed has all 58.
- The development plan of 2024 says that 10 of the 58 did not run. It does not say which.
- [Resolución 147 of April 2026](https://appback.villavicencio.gov.co/download/111066) sets a new network of 47 routes, to be brought in step by step. The list is in a technical document that is not online. An earlier study kept 38 routes as they are, changed 7 and added 2.
- Route numbers in news of 2024 and in a decision of December 2026 are the same as in the decree of 2022.

## Assumptions

- **Lines:** the streets of the decree, drawn over OpenStreetMap. A few street names do not fit the map and are left out. The end points in Covisán, Villa Hermosa, Súper Gas and El Brillante (San Antonio) are approximate, and so is the road through San Antonio.
- **Route 9** has the temporary line of [Resolución 578 of 11 December 2026](https://appback.villavicencio.gov.co/download/128267): it ends in Mesetas because of road works. The end date is not known.
- **Headways:** official for route 9 only (18 minutes). The others are the time of a round trip, with a break of a quarter of it, divided by the number of buses in the decree without the reserve of 20%. That is about 616 buses, or 60% of the fleet, the share that the drivers' union [says is working](https://periodicodelmeta.com/transporte-publico-de-villavicencio-pierde-usuarios-frente-a-las-motos-y-las-plataformas-digitales/) now.
- **Travel times:** 16 km/h in the city, stops included, and 35 km/h on the roads outside it. Route 9 officially takes 120 minutes for a round trip; the feed has 122.
- **Hours:** first and last departure as in the decree, for both directions.
- **Saturdays, Sundays and public holidays:** the decree makes no difference. The feed has the same service on Saturdays and 1.5 times the headway on Sundays and public holidays, as a guess.
- **Stops:** no list is published. Stops are placed about every 400 m, and every 1,000 m outside the city. Buses stop on request.
- **Fares:** Decreto 014 of 2026, COP 3,300 in the city and more to the villages, and COP 100 extra from 19:00 to 6:00 and on Sundays and public holidays. The fares to Los Ocarros and the Guayuriba river are not known; the feed has those of the airport and La Cuncia. Between two villages the higher of the two fares is used.

## Not in the feed

- The branch of route 18 to Contadero, Buenavista and Servitá: its headway is not known.
- Buses to Acacías, Restrepo and other towns.

## Routes

The headway is for working days.

| Route | Name | Hours | Every (min) |
|---|---|---|---|
{table}

Corrections are welcome as an [issue]({REPO}/issues), in Spanish or English. [PROVENANCE.md]({REPO}/blob/main/data/PROVENANCE.md) describes the sources.

Contains data © OpenStreetMap contributors, available under the [ODbL](https://www.openstreetmap.org/copyright).

> **En español:** feed no oficial de las busetas de Villavicencio. Las rutas y sus calles son las del Decreto 530 de 2022. La ciudad está reestructurando el servicio, así que algunas rutas pueden haber cambiado o ya no operar. Los paraderos, las horas de paso y casi todas las frecuencias son estimados.""")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
