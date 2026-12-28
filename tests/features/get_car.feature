Feature: Car details
  As a buyer
  I want the equipment, battery and warranty of one car
  So that I can judge it before visiting the dealer

  Background:
    Given the Autosphere site has the saved stock

  Scenario Outline: Details by id or URL
    When I ask for car "<ref>"
    Then I get car "153758" for 27990 euro at "Groupe Autosphere Waremme Renault"

    Examples:
      | ref |
      | 153758 |
      | fb153758 |
      | https://www.autosphere.be/nl/voertuigen/belgie/renault/r4/auto-demonstratie-renault-r4-e-tech-electric-techno-52-kwh-150-hp-pompe-a-chaleur-carplay-camera-arriere-2025-4300-waremme-fb153758 |

  Scenario: The price is split like on the site, so it matches search_cars
    When I ask for car "153758"
    Then the price is 27990 euro plus a delivery fee of 250 euro, 28240 euro in total

  Scenario: A heat pump named in the dealer title is flagged with its source
    When I ask for car "153758"
    Then the "heat_pump" flag is true from "dealer title"
    And the "tow_hitch" flag is false
    And the battery state of health is 100 percent

  Scenario: A 360° camera in the equipment list is flagged
    When I ask for car "153562"
    Then the "camera_360" flag is true from "equipment list"

  Scenario: A sold car is reported as not found
    When I ask for car "111111" expecting an error
    Then the error mentions "probably sold"

  Scenario: A page without car data is reported as not found
    Given the site serves an empty page for car "222222"
    When I ask for car "222222" expecting an error
    Then the error mentions "probably sold"

  Scenario: A page about another car is refused
    Given the site serves car "153758" for car "333333"
    When I ask for car "333333" expecting an error
    Then the error mentions "another car"

  Scenario: Other site errors are passed on
    Given the site answers "HTTP 500 for /x"
    When I ask for car "153758" expecting an error
    Then the error mentions "HTTP 500"

  Scenario: Nonsense is refused
    When I ask for car "hello" expecting an error
    Then the error mentions "must be an id"
