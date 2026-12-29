# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.1] - 2026-12-29

### Changed

- GitHub Actions are pinned to full commit SHAs, checkouts no longer keep credentials, and the
  release workflow is split into a read-only build job and a publish job that alone may write
  to the repository (#20).

## [1.0.0] - 2026-12-28

First stable release.

### Added

- `search_cars`: brand, model, fuel, condition, price, year, km and postcode + radius filters
  over the Belgian stock of autosphere.be; brand is filtered by the site through its path,
  the rest locally because robots.txt disallows query strings.
- `get_car`: equipment, `heat_pump` / `tow_hitch` / `camera_360` flags with source and
  evidence, battery range and state of health, warranty, availability, Car-Pass link and
  dealer contact.
- `list_dealers`: showrooms with their concessions, optionally by distance.
- New cars without a first registration count as this year in year filters (#2).
- `get_car` splits vehicle price, delivery fee and total, so `price_eur` matches the search (#3).
- Battery capacity from Renault range names, also in French (#4, #13).
- `country: "lu"` for the Luxembourg showrooms (#6).
- Progress notifications while `search_cars` reads list pages (#1).
- CI with a 100% line and branch coverage gate, a weekly live canary (#7), BDD scenarios and a
  tag-driven release workflow (#8).

### Notes

- The site publishes no reservation status (#5).

[Unreleased]: https://github.com/gjoris/autosphere-mcp/compare/v1.0.1...HEAD
[1.0.1]: https://github.com/gjoris/autosphere-mcp/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/gjoris/autosphere-mcp/releases/tag/v1.0.0
