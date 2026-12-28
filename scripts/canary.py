"""Live structure check over stdio, independent of which cars are in stock.

Checks: tools/list, a brand search over several pages whose results respect the
filters, distances from showroom coordinates, get_car on a found car (JSON-LD,
equipment, price block) and list_dealers. Exit code 1 with a reason on the
first failure.
"""

import asyncio
import json
import sys

from mcp import Client
from mcp.client.stdio import StdioServerParameters


def check(cond: bool, msg: str) -> None:
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        sys.exit(1)


async def call(client: Client, tool: str, args: dict) -> dict:
    res = await client.call_tool(tool, args)
    check(not res.is_error, f"{tool}({args}) returned no error")
    return json.loads(res.content[0].text)


async def main() -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "autosphere-mcp"])
    async with Client(params, read_timeout_seconds=300) as client:
        names = {t.name for t in (await client.list_tools()).tools}
        check({"search_cars", "get_car", "list_dealers"} <= names, f"tools/list has all tools ({sorted(names)})")

        r = await call(client, "search_cars", {"brand": "Renault", "postcode": "1000", "limit": 500})
        check(r["site_total"] >= 30, f"Renault stock is plausible ({r['site_total']} cars)")
        check(r["pages_fetched"] >= 2 and r["count"] > 24, "pagination returns more than one page")
        check(all(c["brand"] == "Renault" for c in r["cars"]), "brand filter applied")
        check(all(c["price_eur"] for c in r["cars"]), "every car has a price")
        check(sum(c["distance_km"] is not None for c in r["cars"]) > r["count"] // 2, "most dealers have a distance")
        check(any(c["fuel"] == "elektrisch" for c in r["cars"]), "fuel codes are still understood")

        car = next(c for c in r["cars"] if c["fuel"] == "elektrisch")
        d = await call(client, "get_car", {"car": car["id"]})
        check(d["id"] == car["id"], "get_car returns the same car")
        check(d["price_eur"] == car["price_eur"], f"get_car vehicle price matches the search ({d['price_eur']} vs {car['price_eur']})")
        check(d["total_price_eur"] and d["total_price_eur"] >= d["price_eur"], "price block has a total")
        check(len(d["equipment"]) > 0 or d["battery"] is not None, "detail has equipment or battery data")
        check(d["dealer"]["phone"] and d["dealer"]["postcode"], "detail has dealer contact")

        dl = await call(client, "list_dealers", {"postcode": "1000", "radius_km": 30})
        check(dl["count"] >= 3 and all(s["distance_km"] is not None for s in dl["dealers"]), "showrooms near Brussels")


asyncio.run(main())
