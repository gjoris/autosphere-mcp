"""Step definitions for the behaviour scenarios in tests/features."""

import asyncio
import datetime
import json

import pytest
from mcp import Client
from pytest_bdd import given, parsers, scenarios, then, when

from autosphere_mcp import server
from tests.fakesite import FakeSite, clone, saved_hits

scenarios("features")


@pytest.fixture
def ctx():
    return {}


def run(coro):
    return asyncio.run(coro)


def search(ctx, **kw):
    ctx["res"] = run(server.search_cars(**kw))
    ctx["cars"] = ctx["res"]["cars"]
    return ctx["res"]


def by_id(ctx, cid):
    return next((c for c in ctx["cars"] if c["id"] == cid), None)


# ------------------------------------------------------------------ given


@given("the Autosphere site has the saved stock", target_fixture="site")
def site(monkeypatch):
    s = FakeSite(saved_hits())
    monkeypatch.setattr(server, "fetcher", s)
    return s


@given("the site ignores the brand")
def ignores_brand(site):
    site.ignore_brand = True


@given(parsers.parse("the stock is copied to {n:d} cars"))
def copied(site, n):
    base = site.hits
    site.hits = [clone(base[i % len(base)], i) for i in range(n)]


@given(parsers.parse("car {i:d} repeats car {j:d}"))
def repeats(site, i, j):
    site.hits[i - 1] = site.hits[j - 1]


@given(parsers.parse("the page limit is {n:d}"))
def page_limit(monkeypatch, n):
    monkeypatch.setattr(server, "MAX_PAGES", n)


@given("the stock has a car without price, year and mileage")
def sparse_car(site):
    site.hits.append(clone(site.hits[0], 1, sellingPrice=None, firstRegistration={}, mileage=None))


@given(parsers.parse('the "lu" stock has a car at a dealer in postcode "{pc}"'))
def lu_car_at(site, pc):
    site.lu_hits.append(clone(site.lu_hits[0], 1, dealer__address__postalCode=pc))


@given("the stock has a new car without first registration")
def new_car(site):
    site.hits.append(clone(site.hits[0], 1, category="NEW", firstRegistration={}))


@given(parsers.re(r'the stock has a car at a dealer in postcode "(?P<pc>\d*)"'))
def car_at(site, pc):
    site.hits.append(clone(site.hits[0], 1, dealer__address__postalCode=pc))


@given(parsers.parse('the site answers "{message}" for "{part}"'))
def site_fails_on(site, message, part):
    site.fail_with, site.fail_on = message, part


@given(parsers.parse('the site answers "{message}"'))
def site_fails(site, message):
    site.fail_with = message


@given(parsers.parse('the site serves an empty page for car "{cid}"'))
def empty_detail(site, cid):
    site.details[cid] = "<html></html>"


@given(parsers.parse('the site serves car "{other}" for car "{cid}"'))
def other_detail(site, other, cid):
    site.details[cid] = site.details[other]


@given(parsers.parse('the dealer page has a showroom without coordinates in postcode "{pc}"'))
def dealer_without_geo(site, pc):
    site.extra_dealers.append(
        {"@type": "AutoDealer", "name": "TEST", "address": {"streetAddress": "Test 1", "postalCode": pc, "addressLocality": "KESSEL-LO"}}
    )


# ------------------------------------------------------------------- when


@when(parsers.parse('I search with fuel "{fuel}" near postcode "{pc}" within {km:d} km'))
def w_fuel_near(ctx, fuel, pc, km):
    search(ctx, fuel=fuel, postcode=pc, radius_km=km, limit=500)


@when(parsers.parse('I search the "{country}" stock with fuel "{fuel}" near postcode "{pc}"'))
def w_country(ctx, country, fuel, pc):
    search(ctx, country=country, fuel=fuel, postcode=pc, limit=500)


@when(parsers.parse('I search near postcode "{pc}" within {km:d} km'))
def w_near_radius(ctx, pc, km):
    search(ctx, postcode=pc, radius_km=km, limit=500)


@when(parsers.parse('I search near postcode "{pc}"'))
def w_near(ctx, pc):
    search(ctx, postcode=pc, limit=500)


@when(parsers.parse('I search for brand "{brand}" with fuel "{fuel}"'))
def w_brand_fuel(ctx, site, brand, fuel):
    site.requests.clear()
    search(ctx, brand=brand, fuel=fuel, limit=500)


@when(parsers.parse('I search for brand "{brand}"'))
def w_brand(ctx, brand):
    search(ctx, brand=brand, limit=500)


@when(parsers.parse('I search for model "{model}"'))
def w_model(ctx, model):
    search(ctx, model=model, limit=500)


@when(parsers.parse('I search with condition "{cond}"'))
def w_condition(ctx, cond):
    search(ctx, condition=cond, limit=500)


@when(parsers.parse("I search with price {lo:d} to {hi:d}, year from {y:d} and at most {km:d} km"))
def w_ranges(ctx, lo, hi, y, km):
    search(ctx, price_min=lo, price_max=hi, year_min=y, km_max=km, limit=500)


@when("I search with year from this year")
def w_this_year(ctx):
    search(ctx, year_min=datetime.date.today().year, limit=500)


@when("I search through an MCP client that asks for progress")
def w_client_progress(ctx):
    seen = []

    async def on_progress(progress, total, message):
        seen.append((progress, total, message))

    async def go():
        async with Client(server.server) as client:
            res = await client.call_tool("search_cars", {"limit": 500}, progress_callback=on_progress)
            return json.loads(res.content[0].text)

    ctx["res"] = run(go())
    ctx["progress"] = seen


@when("I search without filters")
def w_all(ctx):
    search(ctx, limit=500)


@when(parsers.parse("I search without filters, limit {n:d}"))
def w_all_limit(ctx, n):
    search(ctx, limit=n)


BAD_INPUT = {
    "with radius 10 only": {"radius_km": 10},
    "with postcode 0000": {"postcode": "0000"},
    "with fuel steam": {"fuel": "steam"},
    "with condition broken": {"condition": "broken"},
    "with country fr": {"country": "fr"},
    "without filters": {},
}


@when(parsers.parse("I search {name} expecting an error"))
def w_search_error(ctx, name):
    with pytest.raises(ValueError) as e:
        run(server.search_cars(**BAD_INPUT[name]))
    ctx["error"] = str(e.value)


@when(parsers.parse('I ask for car "{ref}"'))
def w_car(ctx, ref):
    ctx["car"] = run(server.get_car(ref))


@when(parsers.parse('I ask for car "{ref}" expecting an error'))
def w_car_error(ctx, ref):
    with pytest.raises(ValueError) as e:
        run(server.get_car(ref))
    ctx["error"] = str(e.value)


@when(parsers.parse('I list dealers near postcode "{pc}" within {km:d} km'))
def w_dealers_near_radius(ctx, pc, km):
    ctx["dealers"] = run(server.list_dealers(postcode=pc, radius_km=km))["dealers"]


@when(parsers.parse('I list dealers near postcode "{pc}"'))
def w_dealers_near(ctx, pc):
    ctx["dealers"] = run(server.list_dealers(postcode=pc))["dealers"]


@when("I list all dealers")
def w_dealers(ctx):
    ctx["dealers"] = run(server.list_dealers())["dealers"]


@when("I list dealers with radius 10 only expecting an error")
def w_dealers_bad(ctx):
    with pytest.raises(ValueError) as e:
        run(server.list_dealers(radius_km=10))
    ctx["error"] = str(e.value)


@when("I list all dealers expecting an error")
def w_dealers_error(ctx):
    with pytest.raises(ValueError) as e:
        run(server.list_dealers())
    ctx["error"] = str(e.value)


# ------------------------------------------------------------------- then


@then("every car is electric and at most 50 km away")
def t_ev_50(ctx):
    assert ctx["cars"]
    assert all(c["fuel"] == "elektrisch" and c["distance_km"] <= 50 for c in ctx["cars"])


@then("the cars are sorted by distance")
def t_sorted(ctx):
    d = [c["distance_km"] for c in ctx["cars"]]
    assert d == sorted(d)


@then(parsers.parse('car "{cid}" is in Evere at {km:f} km, not at the {other:f} km of the postcode centroid'))
def t_evere_showroom(ctx, cid, km, other):
    t_evere(ctx, cid, km)
    assert km != other


@then(parsers.parse('car "{cid}" is in Evere at {km:f} km'))
def t_evere(ctx, cid, km):
    c = by_id(ctx, cid)
    assert c["dealer"]["city"] == "Evere" and c["distance_km"] == km


@then(parsers.parse('every car is at a dealer in "{country}"'))
def t_country(ctx, country):
    assert ctx["cars"] and all(c["dealer"]["country"] == country for c in ctx["cars"])


@then(parsers.parse('car "{cid}" is in "{city}" with a distance from its showroom'))
def t_lu_distance(ctx, cid, city):
    c = by_id(ctx, cid)
    assert c["dealer"]["city"] == city and 30 < c["distance_km"] < 80


@then(parsers.parse('every car is a "{brand}"'))
def t_brand(ctx, brand):
    assert ctx["cars"] and all(c["brand"] == brand for c in ctx["cars"])


@then(parsers.parse('only "{prefix}" pages were read'))
def t_pages(site, prefix):
    lists = [p for p in site.requests if p != "/nl/voertuigen/belgie"]
    assert lists and all(p.startswith(prefix) for p in lists)


@then(parsers.parse('no cars are found and the note mentions "{text}"'))
def t_none_note(ctx, text):
    assert ctx["res"]["count"] == 0 and text in ctx["res"]["note"]


@then(parsers.parse('every car has model "{model}"'))
def t_model(ctx, model):
    assert ctx["cars"] and all(c["model"] == model for c in ctx["cars"])


@then(parsers.parse('every car has condition "{cond}"'))
def t_condition(ctx, cond):
    assert ctx["cars"] and all(c["condition"] == cond for c in ctx["cars"])


@then(parsers.parse("every car costs {lo:d} to {hi:d}, is from {y:d} or later and has at most {km:d} km"))
def t_ranges(ctx, lo, hi, y, km):
    assert ctx["cars"]
    this_year = datetime.date.today().year
    assert all(
        lo <= c["price_eur"] <= hi and (c["year"] or (this_year if c["condition"] == "nieuw" else 0)) >= y and c["km"] <= km
        for c in ctx["cars"]
    )


@then("a search with year up to 2000 finds nothing")
def t_year_max(ctx):
    assert run(server.search_cars(year_max=2000))["count"] == 0


@then(parsers.parse('car "{cid}" is in the results'))
def t_present(ctx, cid):
    assert by_id(ctx, cid) is not None


@then(parsers.parse('a search with year up to last year leaves car "{cid}" out'))
def t_last_year(ctx, cid):
    res = run(server.search_cars(year_max=datetime.date.today().year - 1, limit=500))
    assert res["cars"] and all(c["id"] != cid for c in res["cars"])


@then(parsers.parse('car "{cid}" is not in the results'))
def t_absent(ctx, cid):
    assert ctx["cars"] and by_id(ctx, cid) is None


@then(parsers.parse("{n:d} cars are found on {p:d} pages"))
def t_count_pages(ctx, n, p):
    assert ctx["res"]["count"] == n and ctx["res"]["pages_fetched"] == p


@then("progress 1, 2 and 3 of 3 pages was reported")
def t_progress(ctx):
    assert [(p, t) for p, t, _ in ctx["progress"]] == [(1, 3), (2, 3), (3, 3)]
    assert all("page" in m for _, _, m in ctx["progress"])


@then(parsers.parse("the client got {n:d} cars"))
def t_client_cars(ctx, n):
    assert ctx["res"]["count"] == n


@then(parsers.parse("the result says it was truncated after {p:d} pages"))
def t_truncated(ctx, p):
    assert ctx["res"]["pages_fetched"] == p and "stopped after 2 pages" in ctx["res"]["truncated"]


@then(parsers.parse('car "{cid}" is within {km:d} km'))
def t_within(ctx, cid, km):
    assert by_id(ctx, cid)["distance_km"] <= km


@then(parsers.parse('car "{cid}" has no distance and is listed last'))
def t_no_distance(ctx, cid):
    assert ctx["cars"][-1]["id"] == cid and ctx["cars"][-1]["distance_km"] is None


@then(parsers.parse("{n:d} cars are returned, cheapest first"))
def t_limit(ctx, n):
    prices = [c["price_eur"] for c in ctx["cars"]]
    assert ctx["res"]["returned"] == n and prices == sorted(prices)
    assert ctx["res"]["count"] > n


@then(parsers.parse('the error mentions "{text}"'))
def t_error(ctx, text):
    assert text in ctx["error"]


@then(parsers.parse('I get car "{cid}" for {price:d} euro at "{dealer}"'))
def t_car(ctx, cid, price, dealer):
    c = ctx["car"]
    assert c["id"] == cid and c["price_eur"] == price and c["dealer"]["name"] == dealer


@then(parsers.parse("the price is {p:d} euro plus a delivery fee of {fee:d} euro, {total:d} euro in total"))
def t_price_split(ctx, p, fee, total):
    c = ctx["car"]
    assert (c["price_eur"], c["delivery_fee_eur"], c["total_price_eur"]) == (p, fee, total)


@then(parsers.parse('the "{flag}" flag is true from "{source}"'))
def t_flag_true(ctx, flag, source):
    assert ctx["car"][flag]["value"] is True and ctx["car"][flag]["source"] == source


@then(parsers.parse('the "{flag}" flag is false'))
def t_flag_false(ctx, flag):
    assert ctx["car"][flag]["value"] is False


@then(parsers.parse("the battery state of health is {pct:d} percent"))
def t_soh(ctx, pct):
    assert ctx["car"]["battery"]["state_of_health_pct"] == pct


@then(parsers.parse("every showroom is at most {km:d} km away, nearest first"))
def t_dealers_near(ctx, km):
    d = [s["distance_km"] for s in ctx["dealers"]]
    assert d and all(x <= km for x in d) and d == sorted(d)


@then(parsers.parse('a showroom in "{city}" is listed with its concessions'))
def t_showroom(ctx, city):
    s = next(s for s in ctx["dealers"] if s["city"] == city)
    assert s["concessions"] and s["concessions"][0]["name"]


@then(parsers.parse("more than {n:d} showrooms are listed"))
def t_many(ctx, n):
    assert len(ctx["dealers"]) > n


@then("the last showroom has no distance")
def t_last_none(ctx):
    assert ctx["dealers"][-1]["distance_km"] is None
