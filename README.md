# GTFS Villavicencio

GTFS feed for the city buses (*busetas*, transporte público colectivo) of Villavicencio, Colombia: 58 routes in the city and to La Cuncia, Pompeya, Apiay, Santa Rosa and other villages.

**Download:** https://github.com/ColombiaTransit/gtfs-villavicencio/releases/latest/download/gtfs-villavicencio.zip

This feed is unofficial. The routes and their streets are from a municipal decree of December 2022. The city is changing the network, so some routes may have stopped or changed. Stops, passing times and almost all headways are estimates. The [release notes](https://github.com/ColombiaTransit/gtfs-villavicencio/releases/latest) list all routes and assumptions.

## Building and releasing

```sh
pip install 'holidays>=0.60,<1'
python scripts/build_gtfs.py
```

This writes `build/gtfs-villavicencio.zip` from the tables in `data/`. The calendar covers three months from the build date; use `--start` for another date. [PROVENANCE.md](data/PROVENANCE.md) describes every table and how it was made.

*Build and validate GTFS* does the same with tests and the MobilityData validator. *Release GTFS* publishes the feed when the data or scripts change on `main`, and every month to extend the calendar. The download address stays the same.

## Changing a route

1. Change the streets in `sources/itineraries.txt`, or the buses, hours and headway in `sources/routes.csv`. A place that a line must pass goes in `sources/places.csv`.
2. Run `python scripts/build_lines.py` (needs gcc) and `python scripts/make_tables.py`. The numbers of the stops can change.

## Next steps

- Get the technical document of Resolución 147 of 2026 (*Reestructuración Operacional del Sistema de Transporte Público Colectivo Municipal, Abril 2026*) from the Secretaría de Movilidad: it has the 47 routes of the new network.
- Ask for the stops that the Villamov app used to show (`semovi/paraderos.xml`).
- Put route 9 back on its normal line when the road works are done. It is in article 3 of Decreto 530.
