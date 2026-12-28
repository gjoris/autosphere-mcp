"""A fake autosphere.be for behaviour tests.

It serves list pages (24 cars each, /page/N, optional /<brand> segment) in the
same InstantSearchInitialResults format as the real site, built from saved
search hits, plus the saved detail and dealer pages.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from autosphere_mcp import parse
from autosphere_mcp.fetch import FetchError

FIX = Path(__file__).parent / "fixtures"
PAGE_SIZE = 24


def saved_hits(names: tuple[str, ...] = ("list_be", "list_vw_p2")) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for name in names:
        out += parse.parse_list((FIX / f"{name}.html").read_text("utf-8"))["cars"]
    return out


def clone(hit: dict[str, Any], n: int, **changes: Any) -> dict[str, Any]:
    h = copy.deepcopy(hit)
    h["id"] = h["objectID"] = 900000 + n
    for path, value in changes.items():
        keys = path.split("__")
        d = h
        for k in keys[:-1]:
            d = d.setdefault(k, {})
        d[keys[-1]] = value
    return h


def wrap(results: dict[str, Any]) -> str:
    data = {parse.INDEX: {"state": {}, "results": [results]}}
    return '<script>window[Symbol.for("InstantSearchInitialResults")] = ' + json.dumps(data) + ";</script>"


class FakeSite:
    def __init__(self, hits: list[dict[str, Any]]) -> None:
        self.hits = hits
        self.lu_hits = saved_hits(("list_lu",))
        self.requests: list[str] = []
        self.fail_with: str | None = None
        self.fail_on: str | None = None
        self.ignore_brand = False
        self.extra_dealers: list[dict[str, Any]] = []
        self.details = {
            "153758": (FIX / "detail_r4.html").read_text("utf-8"),
            "153562": (FIX / "detail_id3.html").read_text("utf-8"),
        }

    async def get_text(self, path: str) -> str:
        self.requests.append(path)
        if self.fail_with and (self.fail_on is None or self.fail_on in path):
            raise FetchError(self.fail_with)
        if path == parse.DEALERS_PATH:
            extra = json.dumps({"@graph": self.extra_dealers})
            return (FIX / "dealers.html").read_text("utf-8") + f'<script type="application/ld+json">{extra}</script>'

        root = next((r for r in parse.COUNTRIES.values() if path.startswith(r)), None)
        if root is None:
            raise FetchError(f"not found: {path}")
        stock = self.lu_hits if root == parse.COUNTRIES["lu"] else self.hits
        rest = path[len(root):].strip("/").split("/")
        cid = parse.car_id(path)
        if cid:
            if cid in self.details:
                return self.details[cid]
            raise FetchError(f"not found: {path}")
        page = 1
        if len(rest) >= 2 and rest[-2] == "page":
            page = int(rest[-1])
            rest = rest[:-2]
        brand = rest[0] if rest and rest[0] else None
        hits = [h for h in stock if self.ignore_brand or brand is None or parse.slug(h.get("brand")) == brand]
        brands: dict[str, int] = {}
        for h in stock:
            brands[h["brand"]] = brands.get(h["brand"], 0) + 1
        chunk = hits[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        return wrap(
            {
                "index": parse.INDEX,
                "hitsPerPage": PAGE_SIZE,
                "page": page - 1,
                "nbHits": len(hits),
                "nbPages": (len(hits) + PAGE_SIZE - 1) // PAGE_SIZE,
                "hits": chunk,
                "facets": {"brand": brands},
            }
        )
