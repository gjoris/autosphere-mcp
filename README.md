# autosphere-mcp

[![tests](https://github.com/gjoris/autosphere-mcp/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/gjoris/autosphere-mcp/actions/workflows/tests.yml?query=branch%3Amain)
[![live canary](https://github.com/gjoris/autosphere-mcp/actions/workflows/canary.yml/badge.svg)](https://github.com/gjoris/autosphere-mcp/actions/workflows/canary.yml)
[![coverage](https://img.shields.io/badge/coverage-100%25%20lines%20%2B%20branches-brightgreen)](https://github.com/gjoris/autosphere-mcp/blob/main/pyproject.toml)
[![release](https://img.shields.io/github/v/release/gjoris/autosphere-mcp)](https://github.com/gjoris/autosphere-mcp/releases/latest)
[![python](https://img.shields.io/badge/python-%E2%89%A53.12-blue)](https://github.com/gjoris/autosphere-mcp/blob/main/pyproject.toml)
[![license: MIT](https://img.shields.io/github/license/gjoris/autosphere-mcp)](https://github.com/gjoris/autosphere-mcp/blob/main/LICENSE)

Read-only [MCP](https://modelcontextprotocol.io) server for the car stock of
**Groupe Autosphere Belgium** ([autosphere.be](https://www.autosphere.be)), the
Emil Frey dealer group with showrooms mostly in Brussels and Wallonia. The site
lists about 1,200 new, demo and used cars of all its brands.

## Tools

| Tool | What it does |
| --- | --- |
| `search_cars` | Filter by brand, model, fuel, condition (`nieuw`/`demo`/`tweedehands`), price, year and km; with a Belgian `postcode` (+ `radius_km`) every car gets a straight-line `distance_km` and results are sorted by it. `country: "lu"` searches the Luxembourg showrooms instead of the Belgian ones. |
| `get_car` | One car by id (`153758`, `fb153758`) or URL: equipment list, `heat_pump` / `tow_hitch` / `camera_360` flags, battery range and state of health, warranty, availability, Car-Pass link and dealer contact. |
| `list_dealers` | Showrooms (one entry per address with the brand concessions there), optionally sorted by distance to a postcode. |

### Equipment flags

Each flag is `{value, source, evidence}`:

- `true` — listed in the equipment list or in the dealer's title (`source` says which).
- `false` — only for tow hitch and 360° camera: the equipment list is filled in and
  does not have them, while the site's equipment vocabulary has a code for both.
- `null` — not mentioned. The site has **no equipment code for a heat pump**, so a heat
  pump only shows up when the dealer writes it in the title ("Pompe à chaleur",
  "Warmtepomp"). `null` is not proof that the car lacks one.

### Price

`search_cars` gives the vehicle price. Detail pages add a fixed "Leveringsklaar maken"
(delivery preparation) fee, so `get_car` returns `price_eur` (vehicle, same as the search),
`delivery_fee_eur` and `total_price_eur` (what the site calls the total purchase price).

### Battery

`range_new_km` and `range_now_km` come from the site ("Theoretical battery range" and
"Battery health range"); `state_of_health_pct` is their ratio when both are published.
`capacity_kwh` is read from the dealer's title; when the title only has a Renault range
name ("Comfort Range", "Urban Range", "Long Range", Megane "EV40/EV60") the capacity from
Renault's price lists is used and `capacity_source` says `Renault range name`.

## How it reads the site

- List pages (`/nl/voertuigen/belgie[/<brand>][/page/N]`, 24 cars per page) embed the
  first page of Meilisearch results as JSON; detail pages and `/nl/concessies` embed
  schema.org JSON-LD. Everything is parsed as JSON and never executed.
- `robots.txt` disallows `/api/` and every URL with a query string, so the server only
  uses path filters: brand is filtered by the site, everything else locally. A search
  without `brand` reads every list page (~50 pages, about 70 s on a cold cache, instant
  from the cache afterwards). `search_cars` sends MCP progress notifications per page,
  so clients that ask for progress can show it instead of timing out. Pass `brand`
  whenever you can.
- At most one request per 1.1 s, cached for 30 minutes in memory and on disk
  (`~/.cache/autosphere-mcp`); a stale copy (up to a day) is used when the site fails.
- Distances are straight-line km from the showroom coordinates of the dealer page, or
  from the dealer's postcode centroid ([GeoNames](https://www.geonames.org), CC BY 4.0),
  to the centroid of your postcode. Luxembourg dealers only get a distance when the dealer
  page has coordinates for them (no Luxembourg postcode table is bundled).

### autosphere.be vs autosphere-motors.be

autosphere.be is the group's own stock platform with all brands. autosphere-motors.be is
the site of its Volkswagen-group concessions; its used-car pages link to the importer's
My Way and Audi Approved Plus platforms, which this server does not read.

## Limitations

- **No reservation status.** Neither the search results nor the detail page say whether
  a car is reserved or sold; the JSON-LD offer is always `InStock`. `get_car` returns
  `reserved.value = null` with that explanation. A car that disappears from the stock
  is reported as "not found: probably sold or withdrawn". Ask the dealer before you go.
- Versions and titles are written by the dealer, usually in French, and the equipment
  list is not always filled in.

## Install

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
git clone https://github.com/gjoris/autosphere-mcp
claude mcp add --scope user autosphere -- uv run --quiet --directory "$PWD/autosphere-mcp" autosphere-mcp
```

Environment variables: `AUTOSPHERE_MIN_INTERVAL_S` (≥ 1, default 1.1),
`AUTOSPHERE_CACHE_TTL_S` (1800), `AUTOSPHERE_STALE_MAX_S` (86400),
`AUTOSPHERE_CACHE_DIR` (empty or `off` disables the disk cache), `AUTOSPHERE_MAX_PAGES` (80).

## Development

```bash
uv sync
uv run pytest                          # unit + BDD tests, fails under 100% line/branch coverage
uv run python scripts/smoke_stdio.py   # live test over stdio against the real site
uv run python scripts/canary.py        # live structure check (also runs weekly in CI)
```

CI runs the tests on every push and pull request. A weekly [live canary](.github/workflows/canary.yml)
checks that autosphere.be still has the structure the parser relies on and opens an
issue when it does not.

## Disclaimer

Not affiliated with Groupe Autosphere or Emil Frey. The data comes from a third-party
website and can be wrong or outdated; check with the dealer.

## Contributing and releases

See [CONTRIBUTING.md](CONTRIBUTING.md) (TDD/BDD, coverage gate, release steps) and
[CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE)
