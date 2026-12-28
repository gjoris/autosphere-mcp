import json
from pathlib import Path

import pytest

from autosphere_mcp import parse

FIX = Path(__file__).parent / "fixtures"


def page(name):
    return (FIX / f"{name}.html").read_text("utf-8")


def isr(results):
    data = {parse.INDEX: {"state": {}, "results": results}}
    return '<script>window[Symbol.for("InstantSearchInitialResults")] = ' + json.dumps(data) + "</script>"


def ld(*nodes, graph=True):
    body = {"@context": "https://schema.org", "@graph": list(nodes)} if graph else list(nodes)
    return '<script data-testid="json-ld" type="application/ld+json">' + json.dumps(body) + "</script>"


# ------------------------------------------------------------------ list


def test_parse_saved_national_list():
    r = parse.parse_list(page("list_be"))
    assert (r["total"], r["total_pages"], r["page"], r["per_page"]) == (1199, 50, 1, 24)
    assert len(r["cars"]) == 24
    assert r["facets"]["fuelCategory"]["ELECTRIC"] > 0
    assert "Volkswagen" in r["facets"]["brand"]


def test_parse_saved_brand_page():
    r = parse.parse_list(page("list_vw_p2"))
    assert r["page"] == 2 and r["total"] == 309
    assert {h["brand"] for h in r["cars"]} == {"Volkswagen"}


@pytest.mark.parametrize(
    "html,match",
    [
        ("<html></html>", "no search results"),
        ('<script>window[Symbol.for("InstantSearchInitialResults")] = {bad}</script>', "not valid JSON"),
        (isr([]), "no efb-fastback-vehicles results"),
        (isr(["x"]), "no efb-fastback-vehicles results"),
    ],
)
def test_parse_list_errors(html, match):
    with pytest.raises(parse.ParseError, match=match):
        parse.parse_list(html)


def test_parse_list_skips_bad_hits_and_defaults():
    r = parse.parse_list(isr([{"hits": [{"id": 5}, {"id": "x"}, "junk"], "facets": {"brand": {"A": 1}, "bad": 3}}]))
    assert [h["id"] for h in r["cars"]] == [5]
    assert (r["total"], r["total_pages"], r["page"], r["per_page"]) == (0, 0, 1, 24)
    assert r["facets"] == {"brand": {"A": 1}}


def test_summarize_saved_ev():
    hits = {h["id"]: h for h in parse.parse_list(page("list_be"))["cars"]}
    c = parse.summarize(hits[154197])
    assert c["id"] == "154197"
    assert (c["brand"], c["model"], c["fuel"], c["condition"]) == ("Dacia", "Spring", "elektrisch", "tweedehands")
    assert c["price_eur"] == 14990 and c["year"] == 2025 and c["km"] == 2366
    assert c["battery_kwh"] == 26.8
    assert c["dealer"]["city"] == "Evere" and c["dealer"]["postcode"] == "1140" and c["dealer"]["country"] == "BE"
    assert c["url"] == "https://www.autosphere.be/nl/voertuigen/belgie/dacia/spring/auto-fb154197"


def test_summarize_sparse_hit():
    c = parse.summarize({"id": 7, "fuel": "STEAM", "category": "OTHER", "vatReclaimable": "yes", "warranty": {"monthDuration": 0}})
    assert c["fuel"] == "steam" and c["condition"] == "OTHER"
    assert c["vat_reclaimable"] is None and c["warranty_months"] is None
    assert c["dealer"] == {"id": None, "name": None, "street": None, "postcode": None, "city": None, "country": None}
    assert c["url"].endswith("/auto/auto/auto-fb7")
    assert parse.summarize({"id": 8})["fuel"] is None


def test_dealer_street_and_number():
    d = parse.dealer({"dealer": {"address": {"street": "Rue X", "streetNumber": "9", "postalCode": 1140}}, "dealerCountryCode": "BE"})
    assert d["street"] == "Rue X 9" and d["postcode"] == "1140" and d["country"] == "BE"


@pytest.mark.parametrize(
    "text,kwh",
    [("26.8 kWh 65 Hp", 26.8), ("52kWh", 52), ("58 kwh", 58), ("Comfort range", None), (None, None),
     ("5 kWh", None), ("999 kWh", None), ("27,5 kWh", 27.5)],
)
def test_kwh_in(text, kwh):
    assert parse.kwh_in(text) == kwh


@pytest.mark.parametrize(
    "ref,cid",
    [("153758", "153758"), ("fb153758", "153758"), (" 153758 ", "153758"),
     ("https://www.autosphere.be/nl/voertuigen/belgie/renault/r4/auto-x-2025-4300-waremme-fb153758", "153758"),
     ("https://www.autosphere.be/fr/voitures/belgique/renault/r4/x-fb153758?utm=1", "153758"),
     ("hello", None), ("", None), (None, None), ("12", None)],
)
def test_car_id(ref, cid):
    assert parse.car_id(ref) == cid


def test_paths():
    assert parse.list_path() == "/nl/voertuigen/belgie"
    assert parse.list_path("volkswagen", 2) == "/nl/voertuigen/belgie/volkswagen/page/2"
    assert parse.list_path("renault", 1, "lu") == "/nl/voertuigen/luxemburg/renault"
    assert parse.detail_path("153758") == "/nl/voertuigen/belgie/auto/auto/auto-fb153758"
    assert parse.slug("Mercedes-Benz") == "mercedes-benz" and parse.slug("Alfa Romeo") == "alfa-romeo"
    assert parse.slug("Škoda") == "skoda"


def test_number_helpers():
    assert parse._num(True) is None and parse._num("x") is None and parse._num("1,5") == 1.5 and parse._num("3") == 3
    assert parse._int(None) is None and parse._int(2.7) == 2


# --------------------------------------------------------------- JSON-LD


def test_json_ld_handles_lists_bad_json_and_junk():
    html = ld({"@type": "Car", "url": "u"}, graph=False) + '<script type="application/ld+json">{oops</script>' + ld("junk")
    html += '<script type="application/ld+json">["x", {"@type": "Thing"}]</script>'
    assert [n["@type"] for n in parse.json_ld(html)] == ["Car", "Thing"]


def test_parse_detail_without_car():
    assert parse.parse_detail(ld({"@type": "Organization"})) is None


def test_pricing_saved_spring():
    assert parse.pricing(page("detail_spring")) == {"vehicle": 14990, "delivery_fee": 250, "total": 15240}


def test_pricing_missing():
    assert parse.pricing("<html></html>") == {"vehicle": None, "delivery_fee": None, "total": None}


def test_detail_price_breakdown():
    html = page("detail_spring")
    d = parse.detail(parse.parse_detail(html), parse.pricing(html))
    assert (d["price_eur"], d["delivery_fee_eur"], d["total_price_eur"]) == (14990, 250, 15240)


def test_detail_without_pricing_falls_back_to_the_offer_price():
    d = parse.detail(parse.parse_detail(page("detail_spring")))
    assert (d["price_eur"], d["delivery_fee_eur"], d["total_price_eur"]) == (15240, None, 15240)


def test_detail_saved_r4():
    html = page("detail_r4")
    d = parse.detail(parse.parse_detail(html), parse.pricing(html))
    assert d["id"] == "153758"
    assert (d["brand"], d["model"], d["condition"], d["fuel"]) == ("Renault", "R4", "tweedehands", "Elektrisch")
    assert d["price_eur"] == 27990 and d["total_price_eur"] == 28240 and d["km"] == 7651 and d["first_registration"] == "2025-03-05"
    assert (d["power_kw"], d["power_hp"], d["seats"], d["doors"], d["previous_owners"]) == (110, 150, 5, 5, 1)
    assert d["heat_pump"]["value"] is True and d["heat_pump"]["source"] == "dealer title"
    assert d["tow_hitch"]["value"] is False
    assert d["camera_360"]["value"] is False
    assert d["battery"] == {
        "capacity_kwh": 52, "capacity_source": "dealer title", "range_new_km": 405, "range_now_km": 405,
        "state_of_health_pct": 100, "state_of_health_source": "current range / range when new, as published by the site",
    }
    assert d["warranty"] == {"type": "Legale", "months": 12}
    assert d["availability"] == "available" and d["reserved"]["value"] is None
    assert d["dealer"]["phone"] == "019330866" and d["dealer"]["city"] == "Waremme"
    assert d["car_pass_url"].startswith("https://public.car-pass.be/")
    assert d["vat_reclaimable"] is True
    assert "Achteruitrijcamera" in d["equipment"]


def test_detail_saved_id3_has_360_camera_from_equipment():
    d = parse.detail(parse.parse_detail(page("detail_id3")))
    assert d["camera_360"] == {"value": True, "source": "equipment list", "evidence": ["360° camera"]}
    assert d["condition"] == "nieuw" and d["previous_owners"] == 0
    assert d["battery"]["state_of_health_pct"] is None and d["battery"]["range_new_km"] == 478
    assert d["warranty"]["months"] == 60


def test_detail_sparse_car():
    d = parse.detail({"@type": "Car", "offers": {"availability": "https://schema.org/Reserved"},
                      "additionalProperty": [{"name": "Equipment", "value": ""}, "junk", {"value": 1},
                                             {"name": "VAT recoverable", "value": "ja"}],
                      "vehicleEngine": {"enginePower": [{"unitCode": "BHP", "value": 90}, {"unitText": "PS", "value": 1}]}})
    assert d["id"] is None and d["url"] is None and d["warranty"] is None and d["battery"] is None
    assert d["power_hp"] == 90 and d["power_kw"] is None and d["vat_reclaimable"] is None
    assert d["availability"] == "reserved" and d["reserved"]["value"] is True
    assert d["condition"] is None and d["equipment"] == []
    assert d["heat_pump"]["value"] is None and d["tow_hitch"]["value"] is None
    assert parse.detail({"offers": {"availability": "https://schema.org/Odd"}, "itemCondition": "X"})["availability"] == "Odd"


@pytest.mark.parametrize(
    "equipment,title,flag,value,source",
    [
        (["Trekhaak"], None, "tow_hitch", True, "equipment list"),
        ([], "ID.4 | Attache remorque", "tow_hitch", True, "dealer title"),
        (["Bluetooth"], None, "tow_hitch", False, "not in the equipment list (the site has a code for it)"),
        ([], None, "tow_hitch", None, "not mentioned (unknown, not proof of absence)"),
        (["Warmtepomp"], None, "heat_pump", True, "equipment list"),
        (["Bluetooth"], "R5 Techno", "heat_pump", None, "not mentioned (unknown, not proof of absence)"),
        ([], "Caméra 360°", "camera_360", True, "dealer title"),
        (["Area View 360"], None, "camera_360", True, "equipment list"),
    ],
)
def test_equipment_flags(equipment, title, flag, value, source):
    f = parse.equipment_flags(equipment, title)[flag]
    assert f["value"] is value and f["source"] == source


def test_battery_only_range():
    assert parse.battery(None, {"Battery health range": 300})["state_of_health_pct"] is None


# --------------------------------------------------------------- dealers


def test_parse_saved_dealers():
    ds = parse.parse_dealers(page("dealers"))
    assert len(ds) > 50
    evere = [d for d in ds if d["postcode"] == "1140"]
    assert evere and evere[0]["lat"] and evere[0]["lon"] and evere[0]["phone"]


def test_parse_dealers_sparse():
    ds = parse.parse_dealers(ld({"@type": "AutoDealer", "name": "X"}, {"@type": "Thing"}))
    assert ds == [{"name": "X", "phone": None, "street": None, "postcode": None, "city": None,
                   "country": None, "lat": None, "lon": None, "site": None}]


@pytest.mark.parametrize(
    "brand,model,text,kwh",
    [
        ("Renault", "R4", "TECHNO | E-R4 E-TECH COMFORT RANGE", 52),
        ("Renault", "R5", "Evolution Urban Range", 40),
        ("Renault", "R4", "Techno Confort Range 150cv", 52),
        ("Renault", "Grand Scenic", "Esprit Alpine Long Range 220cv", 87),
        ("Renault", "5 E-Tech", "iconic five comfort range", 52),
        ("Renault", "Scenic E-Tech", "Esprit Alpine Long Range", 87),
        ("Renault", "Scenic", "Techno Comfort Range", 60),
        ("Renault", "Megane E-Tech", "Techno EV60 optimum charge", 60),
        ("Renault", "Megane", "Equilibre EV40 boost charge", 40),
        ("Renault", "Megane E-Tech", "Techno", None),
        ("Dacia", "R4", "Comfort Range", None),
        ("Renault", "Clio", "Comfort Range", None),
    ],
)
def test_kwh_from_range_name(brand, model, text, kwh):
    assert parse.kwh_from_range_name(brand, model, text) == kwh


def test_summarize_derives_capacity_from_range_name():
    c = parse.summarize({"id": 1, "brand": "Renault", "model": "R4", "version": "TECHNO | E-R4 E-TECH COMFORT RANGE"})
    assert c["battery_kwh"] == 52 and c["battery_kwh_source"] == "Renault range name"
    c = parse.summarize({"id": 2, "brand": "Dacia", "model": "Spring", "version": "26.8 kWh"})
    assert c["battery_kwh"] == 26.8 and c["battery_kwh_source"] == "dealer title"
    assert parse.summarize({"id": 3})["battery_kwh_source"] is None


def test_detail_derives_capacity_from_range_name():
    car = {"@type": "Car", "brand": {"name": "Renault"}, "model": "R4", "name": "Renault R4 Techno Comfort Range",
           "additionalProperty": [{"name": "Theoretical battery range", "value": 409}]}
    b = parse.detail(car)["battery"]
    assert b["capacity_kwh"] == 52 and b["capacity_source"] == "Renault range name"
