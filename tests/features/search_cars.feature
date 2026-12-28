Feature: Search the Autosphere stock
  As a buyer replacing an electric car
  I want to search the Autosphere stock near my home
  So that I only visit dealers that have a fitting car

  Background:
    Given the Autosphere site has the saved stock

  Scenario: Electric cars within 50 km of Leuven
    When I search with fuel "elektrisch" near postcode "3000" within 50 km
    Then every car is electric and at most 50 km away
    And the cars are sorted by distance
    And car "154197" is in Evere at 20.4 km

  Scenario: Distances use the showroom coordinates when the dealer page knows the postcode
    When I search with fuel "elektrisch" near postcode "3000" within 50 km
    Then car "154197" is in Evere at 20.4 km, not at the 21.2 km of the postcode centroid

  Scenario: A brand is filtered by the site through its path
    When I search for brand "volkswagen" with fuel "ev"
    Then every car is a "Volkswagen"
    And only "/nl/voertuigen/belgie/volkswagen" pages were read

  Scenario: An unknown brand lists the brands in stock
    When I search for brand "Trabant"
    Then no cars are found and the note mentions "Volkswagen"

  Scenario: A brand page that returns other brands is filtered again
    Given the site ignores the brand
    When I search for brand "Dacia"
    Then every car is a "Dacia"

  Scenario Outline: A model is matched against model and version
    When I search for model "<model>"
    Then every car has model "<expected>"

    Examples:
      | model   | expected |
      | ID.3    | ID.3     |
      | id3     | ID.3     |
      | Spring  | Spring   |

  Scenario: Condition filter
    When I search with condition "nieuw"
    Then every car has condition "nieuw"

  Scenario: Price, year and mileage are filtered locally
    When I search with price 15000 to 30000, year from 2025 and at most 20000 km
    Then every car costs 15000 to 30000, is from 2025 or later and has at most 20000 km
    And a search with year up to 2000 finds nothing

  Scenario: Cars without a price, year or mileage are left out of filtered searches
    Given the stock has a car without price, year and mileage
    When I search with price 1 to 999999, year from 1 and at most 999999 km
    Then car "900001" is not in the results

  Scenario: A new car without registration counts as this year
    Given the stock has a new car without first registration
    When I search with year from this year
    Then car "900001" is in the results
    And a search with year up to last year leaves car "900001" out

  Scenario: All pages are read and duplicates are dropped
    Given the stock is copied to 60 cars
    And car 30 repeats car 2
    When I search without filters
    Then 59 cars are found on 3 pages

  Scenario: A long search reports its progress to the MCP client
    Given the stock is copied to 60 cars
    When I search through an MCP client that asks for progress
    Then progress 1, 2 and 3 of 3 pages was reported
    And the client got 60 cars

  Scenario: The number of pages is capped
    Given the stock is copied to 60 cars
    And the page limit is 2
    When I search without filters
    Then the result says it was truncated after 2 pages

  Scenario: A dealer outside the showroom list uses its postcode centroid
    Given the stock has a car at a dealer in postcode "3010"
    When I search near postcode "3000" within 5 km
    Then car "900001" is within 5 km

  Scenario Outline: A dealer without a known postcode has no distance
    Given the stock has a car at a dealer in postcode "<postcode>"
    And the dealer page has a showroom without coordinates in postcode "3010"
    When I search near postcode "3000"
    Then car "900001" has no distance and is listed last

    Examples:
      | postcode |
      | 0999     |
      |          |

  Scenario: Distances still work when the dealer page fails
    Given the site answers "HTTP 500 for /nl/concessies" for "/nl/concessies"
    When I search with fuel "elektrisch" near postcode "3000" within 50 km
    Then car "154197" is in Evere at 21.2 km

  Scenario: Results are limited and sorted by price without a postcode
    When I search without filters, limit 3
    Then 3 cars are returned, cheapest first

  Scenario: Luxembourg stock on request
    When I search the "lu" stock with fuel "elektrisch" near postcode "6700"
    Then every car is at a dealer in "LU"
    And car "154369" is in "Dudelange" with a distance from its showroom

  Scenario: A Luxembourg dealer missing from the showroom list has no distance
    Given the "lu" stock has a car at a dealer in postcode "6700"
    When I search the "lu" stock with fuel "elektrisch" near postcode "6700"
    Then car "900001" has no distance and is listed last

  Scenario Outline: Wrong input is refused
    When I search with <input> expecting an error
    Then the error mentions "<message>"

    Examples:
      | input                  | message               |
      | radius 10 only         | requires postcode     |
      | postcode 0000          | unknown Belgian       |
      | fuel steam             | unknown fuel          |
      | condition broken       | unknown condition     |
      | country fr             | unknown country       |

  Scenario: Site errors are passed on
    Given the site answers "HTTP 429 for /x: the site is rate-limiting"
    When I search without filters expecting an error
    Then the error mentions "rate-limiting"
