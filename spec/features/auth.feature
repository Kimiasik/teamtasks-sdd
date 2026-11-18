# Специфікація SRS v1.0 — сценарії автентифікації
Feature: Автентифікація користувачів
  Щоб працювати з даними команди,
  член команди входить за email і паролем та отримує токен доступу.

  Background:
    Given у системі існує активний користувач "olena@team.ua" з роллю "учасник" і паролем "Passw0rd!"

  @SC-AUTH-01 @REQ-F-001
  Scenario: Успішний вхід
    When надсилається POST /auth/login з email "olena@team.ua" і паролем "Passw0rd!"
    Then система відповідає кодом 200
    And відповідь містить токен доступу і час його закінчення через 24 години

  @SC-AUTH-02 @REQ-F-001
  Scenario Outline: Невдалий вхід не розкриває, яке саме поле хибне
    When надсилається POST /auth/login з email "<email>" і паролем "<password>"
    Then система відповідає кодом 401
    And код помилки "invalid_credentials"

    Examples:
      | email          | password  |
      | olena@team.ua  | wrong-pwd |
      | nobody@team.ua | Passw0rd! |

  @SC-AUTH-03 @REQ-F-004
  Scenario: Деактивований користувач не може увійти
    Given керівник деактивував користувача "olena@team.ua"
    When надсилається POST /auth/login з email "olena@team.ua" і паролем "Passw0rd!"
    Then система відповідає кодом 401
    And код помилки "invalid_credentials"

  @SC-AUTH-04 @REQ-F-002
  Scenario: Запит без токена доступу
    When надсилається GET /projects без заголовка Authorization
    Then система відповідає кодом 401
    And код помилки "unauthenticated"

  @SC-AUTH-05 @REQ-NF-003 @REQ-F-002
  Scenario: Прострочений токен доступу
    Given користувач "olena@team.ua" отримав токен доступу
    And з моменту видачі токена минуло 24 години 1 хвилина
    When надсилається GET /projects з цим токеном
    Then система відповідає кодом 401
    And код помилки "unauthenticated"
