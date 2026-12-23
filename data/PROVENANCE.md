# Where the data comes from

| Source | What | Rights |
|---|---|---|
| [Decreto 1000-24/530](https://appback.villavicencio.gov.co/download/1671), 21 December 2022, article 3 | Streets in both directions, number of buses and hours of 58 routes | public document |
| [Resolución 578](https://appback.villavicencio.gov.co/download/128267), 11 December 2026 | Temporary line, headway, buses, length and time of route 9 | public document |
| [Resolución 147](https://appback.villavicencio.gov.co/download/111066), 22 April 2026 | New network of 47 routes; the routes themselves are in a document that is not online | public document |
| Decreto 014 of 2026, from [Villavo Noticias](https://www.villavonoticias.com/estas-son-las-nuevas-tarifas-del-servicio-de-transporte-publico-colectivo-en-lvillavicencio/) | Fares per zone | facts from the news |
| [OpenStreetMap](https://www.openstreetmap.org/copyright), 23 December 2026, in `sources/osm/` | Streets, one-way streets, names, places | ODbL |

Not used for the routes: [Decreto 256 of 2014](https://appback.villavicencio.gov.co/download/2842) (65 routes with other numbers) and [Decreto 158 of 2018](https://appback.villavicencio.gov.co/download/2525) (58 routes, not listed).

## Tables

- `routes.csv`: names, destinations and hours of `sources/routes.csv`, with the headway. `headway_source` is `official` or `estimated`.
- `shapes.csv`: made by `scripts/build_lines.py` from `sources/itineraries.txt`.
- `patterns.csv`, `stops.csv`: made by `scripts/make_tables.py`. All stops are estimated. `zone` is the fare zone; outside the city it is the nearest village with a fare.
- `fares.csv`: price per zone in COP. The surcharge is in `scripts/build_gtfs.py`.

## How the lines were drawn

The decree is a scan. Its street lists were read with OCR and corrected by hand. For each direction the script looks for the shortest way over the road network that uses the streets in the given order. Driving on another street counts double, leaving out a street counts as 1,500 m, turning round as 500 m. One-way streets are respected.

- Carrera 29 and Transversal 29 of the decree are Avenida Alfonso López on the map; Calle 35 is Avenida Catama; Calle 15 and Calle 24 Este east of the Anillo Vial are Avenida Los Maracos.
- Streets that did not fit most often: Carrera 33b and Carrera 34 in the centre (short links), Calle 17 Sur in Villa Hermosa, Calle 37a in Mesetas and Calle 10 bis at the Central de Abastos.
- The round trip of route 9 is 32.6 km in the feed and 30.7 km in the resolution.
- Routes 39 and 44 are loops from San Antonio: direction 0 is the first column of the decree and direction 1 the second.
- For route 9 the decree has the two directions the other way round. Here direction 0 leaves Charrascal, as in the resolution.
- Vereda Villa Suiza of the decree is taken to be Bella Suiza, the name in the fare decree.
- Route 6 ends at 13 de Mayo in the decree; this feed ends it in La Reliquia, because the position of 13 de Mayo is not known.

## How the headways were calculated

Round trip = both travel times + a break of a quarter of that, at least 10 and at most 30 minutes. Headway = round trip / (buses / 1.2). The buses in the decree include a reserve of 20% (article 3, first paragraph). For route 9 the resolution gives 120 + 30 minutes with 8 buses, which is 18.75 minutes; it says 18.
