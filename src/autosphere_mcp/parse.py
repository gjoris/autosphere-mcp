"""Parsers for autosphere.be pages.

The site is a Next.js app on top of a Meilisearch index ("efb-fastback-vehicles").
List pages embed the first page of search results as
``window[Symbol.for("InstantSearchInitialResults")] = {...}``; detail pages and
the dealer page embed schema.org JSON-LD. Both are read as JSON only; nothing
from the page is ever executed.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

BASE_URL = "https://www.autosphere.be"
LIST_ROOT = "/nl/voertuigen/belgie"
COUNTRIES = {"be": LIST_ROOT, "lu": "/nl/voertuigen/luxemburg"}
DEALERS_PATH = "/nl/concessies"
INDEX = "efb-fastback-vehicles"

CATEGORIES = {"NEW": "nieuw", "DEMO": "demo", "USED": "tweedehands"}
FUELS = {
    "ELECTRIC": "elektrisch",
    "GASOLINE": "benzine",
    "DIESEL": "diesel",
    "HYBRID": "hybride",
    "HYBRID_GASOLINE": "hybride",
    "HYBRID_DIESEL": "hybride",
    "ELECTRIC_GASOLINE": "hybride",
    "ELECTRIC_DIESEL": "hybride",
    "LPG": "lpg",
    "CNG": "cng",
}

_ISR = re.compile(r'window\[Symbol\.for\("InstantSearchInitialResults"\)\]\s*=\s*(\{.*?\})\s*;?\s*</script>', re.S)
_LD = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S)


class ParseError(ValueError):
    pass


# ----------------------------------------------------------------- helpers


def norm(s: Any) -> str:
    """Lowercase, strip accents, keep letters and digits as space-separated tokens."""
    t = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", t))


def slug(s: Any) -> str:
    return "-".join(norm(s).split())


def _num(v: Any) -> int | float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        f = float(str(v).replace(",", "."))
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


def _int(v: Any) -> int | None:
    n = _num(v)
    return int(n) if n is not None else None


def _d(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def car_id(ref: Any) -> str | None:
    """'153758', 'fb153758' or a detail URL ending in -fb153758 -> '153758'."""
    s = str(ref or "").strip()
    m = re.search(r"(?:^|[-/])fb(\d{3,})(?:[/?#]|$)", s) or re.fullmatch(r"(?:fb)?(\d{3,})", s)
    return m.group(1) if m else None


def detail_path(cid: str) -> str:
    """A path the site redirects to the car's canonical URL (the slug is not checked)."""
    return f"{LIST_ROOT}/auto/auto/auto-fb{cid}"


def list_path(brand_slug: str | None = None, page: int = 1, country: str = "be") -> str:
    p = COUNTRIES[country] + (f"/{brand_slug}" if brand_slug else "")
    return p + (f"/page/{page}" if page > 1 else "")


# --------------------------------------------------------------- list pages


def parse_list(page: str) -> dict[str, Any]:
    m = _ISR.search(page)
    if not m:
        raise ParseError("no search results in the page (site layout changed?)")
    try:
        data = json.loads(m.group(1))
    except ValueError as e:
        raise ParseError(f"search results are not valid JSON: {e}") from None
    block = _d(_d(data).get(INDEX))
    results = block.get("results")
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        raise ParseError(f"no {INDEX} results in the page (site layout changed?)")
    r = results[0]
    hits = [h for h in r.get("hits") or [] if isinstance(h, dict) and _int(h.get("id")) is not None]
    return {
        "cars": hits,
        "total": _int(r.get("nbHits")) or 0,
        "total_pages": _int(r.get("nbPages")) or 0,
        "page": (_int(r.get("page")) or 0) + 1,
        "per_page": _int(r.get("hitsPerPage")) or 24,
        "facets": {k: v for k, v in _d(r.get("facets")).items() if isinstance(v, dict)},
    }


_KWH = re.compile(r"(\d{2,3}(?:[.,]\d)?)\s*-?\s*kwh", re.I)


def kwh_in(text: Any) -> int | float | None:
    m = _KWH.search(str(text or ""))
    if not m:
        return None
    v = _num(m.group(1))
    return v if v is not None and 10 <= v <= 250 else None


# Renault sells its EVs by range name; the capacities are those of Renault's
# Belgian price lists (R5: https://cdn.group.renault.com/ren/nl/brochures-en-prijslijsten/prijslijsten/renault5-prijslijst.pdf.asset.pdf/38160bb885.pdf,
# R4: https://cdn.group.renault.com/ren/nl/brochures-en-prijslijsten/prijslijsten/renault4-prijslijst.pdf.asset.pdf/7751fd6ff2.pdf).
_RANGE_NAMES: list[tuple[set[str], str, float]] = [
    ({"r4", "4", "r5", "5"}, "comfort range", 52),
    ({"r4", "4", "r5", "5"}, "confort range", 52),
    ({"r4", "4", "r5", "5"}, "urban range", 40),
    ({"scenic", "grand scenic"}, "long range", 87),
    ({"scenic", "grand scenic"}, "comfort range", 60),
    ({"scenic", "grand scenic"}, "confort range", 60),
]
_MEGANE_EV = re.compile(r"\bev\s?(40|60)\b")


def kwh_from_range_name(brand: Any, model: Any, text: Any) -> int | float | None:
    """Capacity implied by a Renault range name ("Comfort Range", "EV60"); None if unknown."""
    if norm(brand) != "renault":
        return None
    m = norm(model).replace(" e tech", "").strip()
    t = norm(text)
    if m.startswith("megane"):
        hit = _MEGANE_EV.search(t)
        return int(hit.group(1)) if hit else None
    for models, name, kwh in _RANGE_NAMES:
        if m in models and name in t:
            return kwh
    return None


def capacity(brand: Any, model: Any, text: Any) -> tuple[int | float | None, str | None]:
    if (v := kwh_in(text)) is not None:
        return v, "dealer title"
    if (v := kwh_from_range_name(brand, model, text)) is not None:
        return v, "Renault range name"
    return None, None


def dealer(hit: dict[str, Any]) -> dict[str, Any]:
    d = _d(hit.get("dealer"))
    a = _d(d.get("address"))
    street = " ".join(str(x) for x in (a.get("street"), a.get("streetNumber")) if x) or None
    return {
        "id": d.get("id"),
        "name": d.get("name"),
        "street": street,
        "postcode": str(a["postalCode"]) if a.get("postalCode") else None,
        "city": a.get("city"),
        "country": a.get("countryCode") or hit.get("dealerCountryCode"),
    }


def summarize(hit: dict[str, Any]) -> dict[str, Any]:
    cid = str(_int(hit.get("id")))
    reg = _d(hit.get("firstRegistration"))
    w = _d(hit.get("warranty"))
    brand, model = hit.get("brand"), hit.get("model")
    kwh, kwh_source = capacity(brand, model, hit.get("version"))
    return {
        "id": cid,
        "brand": brand,
        "model": model,
        "version": hit.get("version"),
        "condition": CATEGORIES.get(str(hit.get("category")), hit.get("category")),
        "fuel": FUELS.get(str(hit.get("fuel")), str(hit.get("fuel") or "").lower() or None),
        "price_eur": _int(hit.get("sellingPrice")),
        "old_price_eur": _int(hit.get("oldPrice")),
        "catalog_price_eur": _int(hit.get("catalogPrice")),
        "vat_reclaimable": hit.get("vatReclaimable") if isinstance(hit.get("vatReclaimable"), bool) else None,
        "year": _int(reg.get("year")),
        "first_registration": reg.get("date"),
        "km": _int(hit.get("mileage")),
        "battery_kwh": kwh,
        "battery_kwh_source": kwh_source,
        "warranty_months": _int(w.get("monthDuration")) or None,
        "warranty_label": w.get("label"),
        "dealer": dealer(hit),
        "photo": hit.get("mainPhoto"),
        "url": f"{BASE_URL}{LIST_ROOT}/{slug(brand) or 'auto'}/{slug(model) or 'auto'}/auto-fb{cid}",
    }


# -------------------------------------------------------------- JSON-LD


def json_ld(page: str) -> list[dict[str, Any]]:
    """All JSON-LD nodes in the page, with @graph flattened."""
    out: list[dict[str, Any]] = []
    for m in _LD.finditer(page):
        try:
            data = json.loads(m.group(1))
        except ValueError:
            continue
        items = data if isinstance(data, list) else [data]
        for it in items:
            if not isinstance(it, dict):
                continue
            graph = it.get("@graph")
            if isinstance(graph, list):
                out += [g for g in graph if isinstance(g, dict)]
            else:
                out.append(it)
    return out


def parse_detail(page: str) -> dict[str, Any] | None:
    for node in json_ld(page):
        if node.get("@type") == "Car":
            return node
    return None


# ---------------------------------------------------------------- pricing

_PRICE_PARTS = {
    "vehicle": "vehicles-price-amount",
    "delivery_fee": "vehicles-details-pricing-delivery",
    "total": "vehicles-details-pricing-total",
}


def _euros(text: str) -> int | None:
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def pricing(page: str) -> dict[str, int | None]:
    """The price block of a detail page: vehicle price + "Leveringsklaar maken" = total.

    The JSON-LD offer price is the total; search hits carry the vehicle price.
    """
    out: dict[str, int | None] = {}
    for key, testid in _PRICE_PARTS.items():
        m = re.search(rf'data-testid="{testid}"[^>]*>([^<]*)<', page)
        out[key] = _euros(m.group(1)) if m else None
    return out


# --------------------------------------------------------- equipment flags

_FLAGS = {
    "heat_pump": re.compile(r"warmtepomp|heat\s*-?pump|pompe\s+[aà]\s+chaleur|w[aä]rmepumpe", re.I),
    "tow_hitch": re.compile(r"trekhaak|attelage|attache[\s-]*remorque|tow\s*(bar|hitch)|anh[aä]ngerkupplung|crochet", re.I),
    "camera_360": re.compile(
        r"(camera|cam[eé]ra|cam\b|view|vision|zicht)[^\n.;|]{0,25}360|360\s*°?[^\n.;|]{0,25}(camera|cam[eé]ra|cam\b|view|vision|zicht)|around\s*view",
        re.I,
    ),
}
# The site's equipment vocabulary has a code for these, so a car whose
# equipment list is filled in but lacks them most likely does not have them.
# There is no code for a heat pump: it only shows up in the dealer's title.
_HAS_CODE = {"tow_hitch", "camera_360"}


def equipment_flags(equipment: list[str], title: str | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, rx in _FLAGS.items():
        eq = [ln for ln in equipment if rx.search(ln)]
        in_title = bool(title and rx.search(title))
        if eq:
            flag = {"value": True, "source": "equipment list", "evidence": eq[:5]}
        elif in_title:
            flag = {"value": True, "source": "dealer title", "evidence": [title]}
        elif name in _HAS_CODE and equipment:
            flag = {"value": False, "source": "not in the equipment list (the site has a code for it)", "evidence": []}
        else:
            flag = {"value": None, "source": "not mentioned (unknown, not proof of absence)", "evidence": []}
        out[name] = flag
    return out


# ---------------------------------------------------------------- details

_AVAILABILITY = {
    "InStock": "available",
    "LimitedAvailability": "limited",
    "PreOrder": "pre-order",
    "SoldOut": "sold",
    "OutOfStock": "sold",
    "Reserved": "reserved",
}
_CONDITION = {"NewCondition": "nieuw", "UsedCondition": "tweedehands", "RefurbishedCondition": "gereviseerd"}


def _props(car: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    equipment: list[str] = []
    props: dict[str, Any] = {}
    for p in car.get("additionalProperty") or []:
        if not isinstance(p, dict) or not p.get("name"):
            continue
        name, value = str(p["name"]), p.get("value")
        if name == "Equipment":
            if value:
                equipment.append(str(value).strip())
        else:
            props[name] = value
    return equipment, props


def _tail(url: Any) -> str | None:
    s = str(url or "")
    return s.rsplit("/", 1)[-1] or None if s else None


def battery(title: str | None, props: dict[str, Any], brand: Any = None, model: Any = None) -> dict[str, Any] | None:
    theo = _num(props.get("Theoretical battery range"))
    health = _num(props.get("Battery health range"))
    kwh, source = capacity(brand, model, title)
    if theo is None and health is None and kwh is None:
        return None
    soh = round(100 * health / theo) if theo and health is not None else None
    return {
        "capacity_kwh": kwh,
        "capacity_source": source,
        "range_new_km": theo,
        "range_now_km": health,
        "state_of_health_pct": soh,
        "state_of_health_source": (
            "current range / range when new, as published by the site" if soh is not None else None
        ),
    }


def detail(car: dict[str, Any], prices: dict[str, int | None] | None = None) -> dict[str, Any]:
    url = str(car.get("url") or "")
    cid = car_id(url)
    offer = _d(car.get("offers"))
    seller = _d(offer.get("seller"))
    addr = _d(seller.get("address"))
    w = _d(offer.get("warranty"))
    engine = _d(car.get("vehicleEngine"))
    power = {}
    for p in engine.get("enginePower") or []:
        p = _d(p)
        unit = p.get("unitCode") or p.get("unitText")
        if unit == "KWT":
            power["kw"] = _num(p.get("value"))
        elif unit in ("HP", "BHP"):
            power["hp"] = _num(p.get("value"))
    equipment, props = _props(car)
    title = car.get("name")
    avail = _tail(offer.get("availability"))
    out: dict[str, Any] = {
        "id": cid,
        "title": title,
        "brand": _d(car.get("brand")).get("name"),
        "model": car.get("model"),
        "version": car.get("vehicleConfiguration"),
        "condition": _CONDITION.get(_tail(car.get("itemCondition")) or "", _tail(car.get("itemCondition"))),
        "fuel": car.get("fuelType"),
        "body": car.get("bodyType"),
        "color": car.get("color"),
        "gearbox": car.get("vehicleTransmission"),
        "power_kw": power.get("kw"),
        "power_hp": power.get("hp"),
        "seats": _int(car.get("vehicleSeatingCapacity")),
        "doors": _int(car.get("numberOfDoors")),
        "previous_owners": _int(car.get("numberOfPreviousOwners")),
        "first_registration": car.get("dateVehicleFirstRegistered"),
        "km": _int(_d(car.get("mileageFromOdometer")).get("value")),
        # Vehicle price as in search_cars; the offer price is the total incl. delivery fee.
        "price_eur": (prices or {}).get("vehicle") or _int(offer.get("price")),
        "delivery_fee_eur": (prices or {}).get("delivery_fee"),
        "total_price_eur": (prices or {}).get("total") or _int(offer.get("price")),
        "vat_reclaimable": props.get("VAT recoverable") if isinstance(props.get("VAT recoverable"), bool) else None,
        "availability": _AVAILABILITY.get(avail or "", avail),
        # The site shows no reservation badge; "InStock" is not proof that nobody reserved it.
        "reserved": {
            "value": True if avail == "Reserved" else None,
            "source": "schema.org offer availability; the site publishes no reservation status, ask the dealer",
        },
        "arrival_date": props.get("Arrival date"),
        "warranty": (
            {
                "type": w.get("description"),
                "months": _int(_d(w.get("durationOfWarranty")).get("value")),
            }
            if w
            else None
        ),
        "battery": battery(title, props, _d(car.get("brand")).get("name"), car.get("model")),
        "charging_cable": props.get("Charging cable"),
        "car_pass_url": _d(car.get("subjectOf")).get("url"),
        "dealer": {
            "name": seller.get("name"),
            "phone": seller.get("telephone"),
            "street": addr.get("streetAddress"),
            "postcode": str(addr["postalCode"]) if addr.get("postalCode") else None,
            "city": addr.get("addressLocality"),
            "country": addr.get("addressCountry"),
        },
        "equipment": equipment,
        "url": url or None,
        "description": car.get("description"),
    }
    out.update(equipment_flags(equipment, title))
    return out


# ----------------------------------------------------------------- dealers


def parse_dealers(page: str) -> list[dict[str, Any]]:
    out = []
    for node in json_ld(page):
        if node.get("@type") != "AutoDealer":
            continue
        a = _d(node.get("address"))
        g = _d(node.get("geo"))
        lat, lon = _num(g.get("latitude")), _num(g.get("longitude"))
        out.append(
            {
                "name": node.get("name"),
                "phone": node.get("telephone"),
                "street": a.get("streetAddress"),
                "postcode": str(a["postalCode"]) if a.get("postalCode") else None,
                "city": a.get("addressLocality"),
                "country": a.get("addressCountry"),
                "lat": lat,
                "lon": lon,
                "site": node.get("url"),
            }
        )
    return out
