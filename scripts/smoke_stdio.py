"""Live smoke test over stdio: tools/list, then electric cars within 50 km of a postcode.

Usage: uv run python scripts/smoke_stdio.py [postcode]   (default 3000 Leuven)
"""

import asyncio
import json
import sys
import time

from mcp import Client
from mcp.client.stdio import StdioServerParameters


POSTCODE = sys.argv[1] if len(sys.argv) > 1 else "3000"


async def main() -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "autosphere-mcp"])
    async with Client(params, read_timeout_seconds=300) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])
        t0 = time.time()
        res = await client.call_tool(
            "search_cars", {"fuel": "elektrisch", "postcode": POSTCODE, "radius_km": 50, "limit": 500}
        )
        data = json.loads(res.content[0].text)
        print(f"search: {data['count']} electric cars within 50 km of {POSTCODE} "
              f"(site total {data['site_total']}, {data['pages_fetched']} pages, {time.time() - t0:.1f}s)")
        for c in data["cars"]:
            d = c["dealer"]
            print(f"  {c['distance_km']:5.1f} km  EUR {c['price_eur']:>6}  {c['year']}  {c['km']:>6} km  "
                  f"{c['brand']} {c['model']} {str(c['battery_kwh']):>5} kWh  {(c['version'] or '')[:40]:40}  "
                  f"{d['name']} ({d['city']})")
        dealers = await client.call_tool("list_dealers", {"postcode": POSTCODE, "radius_km": 50})
        print("showrooms within 50 km:", [(s["city"], s["distance_km"]) for s in json.loads(dealers.content[0].text)["dealers"]])
        if not data["cars"]:
            sys.exit(1)
        det = await client.call_tool("get_car", {"car": data["cars"][0]["id"]})
        d = json.loads(det.content[0].text)
        print("get_car:", {k: d[k] for k in ("title", "price_eur", "availability")})
        for k in ("heat_pump", "tow_hitch", "camera_360", "battery", "warranty", "reserved", "dealer"):
            print(f"  {k}: {d[k]}")


asyncio.run(main())
