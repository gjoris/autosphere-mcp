Feature: Dealers
  As a buyer
  I want to know which Autosphere showrooms are near me
  So that I can plan a visit

  Background:
    Given the Autosphere site has the saved stock

  Scenario: Showrooms near Leuven
    When I list dealers near postcode "3000" within 40 km
    Then every showroom is at most 40 km away, nearest first
    And a showroom in "EVERE" is listed with its concessions

  Scenario: All showrooms without a postcode
    When I list all dealers
    Then more than 20 showrooms are listed

  Scenario: A showroom without coordinates uses its postcode
    Given the dealer page has a showroom without coordinates in postcode "3010"
    When I list dealers near postcode "3000" within 5 km
    Then a showroom in "KESSEL-LO" is listed with its concessions

  Scenario: A showroom without coordinates or known postcode has no distance
    Given the dealer page has a showroom without coordinates in postcode "0999"
    When I list dealers near postcode "3000"
    Then the last showroom has no distance

  Scenario: Wrong input and site errors
    When I list dealers with radius 10 only expecting an error
    Then the error mentions "requires postcode"
    Given the site answers "HTTP 500 for /nl/concessies"
    When I list all dealers expecting an error
    Then the error mentions "HTTP 500"
