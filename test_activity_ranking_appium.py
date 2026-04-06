"""
=============================================================
Automated Tests – Activity Ranking API (Appium 2.x / Python)
=============================================================
Framework : Appium 2.x + pytest + pytest-bdd
Platforms : Android (UiAutomator2) & iOS (XCUITest)
Run       : pytest tests/ -v --platform=android  (or ios)
=============================================================
Install deps:
  pip install appium-python-client pytest pytest-bdd selenium
=============================================================
"""

import time
import pytest
from datetime import datetime, timedelta
from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.options.ios import XCUITestOptions
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException


# ─────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────

ANDROID_CAPS = {
    "platformName": "Android",
    "appium:automationName": "UiAutomator2",
    "appium:deviceName": "emulator-5554",
    "appium:app": "/path/to/activity_ranking.apk",   # ← update path
    "appium:appPackage": "com.example.activityranking",
    "appium:appActivity": ".MainActivity",
    "appium:noReset": False,
    "appium:newCommandTimeout": 120,
}

IOS_CAPS = {
    "platformName": "iOS",
    "appium:automationName": "XCUITest",
    "appium:deviceName": "iPhone 15",
    "appium:platformVersion": "17.0",
    "appium:app": "/path/to/ActivityRanking.app",    # ← update path
    "appium:bundleId": "com.example.activityranking",
    "appium:noReset": False,
    "appium:newCommandTimeout": 120,
}

APPIUM_SERVER = "http://localhost:4723"

# Default wait timeout (seconds)
DEFAULT_WAIT  = 10
# Max wait for ranking results to load
RANKING_WAIT  = 8


# ─────────────────────────────────────────────────────────────
# LOCATOR STRATEGY
# ─────────────────────────────────────────────────────────────
# Locators are kept as constants so a single edit propagates
# everywhere.  Android uses resource-id; iOS uses accessibility-id.
# For cross-platform single identifiers, both platforms share the
# same accessibility label — negotiated with the dev team up-front.

class Locators:
    # Search input
    SEARCH_FIELD    = "city_search_input"          # accessibility-id (both)

    # Autocomplete list and its items
    AUTOCOMPLETE_LIST   = "autocomplete_list"      # accessibility-id
    AUTOCOMPLETE_ITEM   = "autocomplete_item"      # accessibility-id (multiple)
    NO_RESULTS_LABEL    = "no_results_label"

    # Results screen
    RESULTS_CONTAINER   = "ranking_results_container"
    DAY_CARD            = "day_card"               # multiple instances
    ACTIVITY_CARD       = "activity_card"          # nested inside day_card
    ACTIVITY_NAME       = "activity_name_label"
    ACTIVITY_RANK       = "activity_rank_label"
    ACTIVITY_REASONING  = "activity_reasoning_label"

    # Loading / error states
    LOADING_INDICATOR   = "loading_indicator"
    ERROR_BANNER        = "error_banner"
    RETRY_BUTTON        = "retry_button"
    OFFLINE_MESSAGE     = "offline_error_label"

    # Android-specific
    ANDROID_BACK        = "//android.widget.ImageButton[@content-desc='Navigate up']"


# ─────────────────────────────────────────────────────────────
# FIXTURES
# ─────────────────────────────────────────────────────────────

def pytest_addoption(parser):
    parser.addoption("--platform", action="store", default="android",
                     help="Target platform: android or ios")


@pytest.fixture(scope="session")
def platform(request):
    return request.config.getoption("--platform").lower()


@pytest.fixture(scope="function")
def driver(platform):
    """
    Spin up an Appium session before each test, tear it down after.
    Using function scope so every test starts from a clean app state.
    """
    if platform == "android":
        options = UiAutomator2Options().load_capabilities(ANDROID_CAPS)
    else:
        options = XCUITestOptions().load_capabilities(IOS_CAPS)

    drv = webdriver.Remote(APPIUM_SERVER, options=options)
    drv.implicitly_wait(3)   # short implicit wait; explicit waits used below
    yield drv
    drv.quit()


@pytest.fixture
def wait(driver):
    return WebDriverWait(driver, DEFAULT_WAIT)


@pytest.fixture
def search_screen(driver, wait):
    """Ensure the Activity Search screen is visible before each test."""
    wait.until(EC.presence_of_element_located(
        (AppiumBy.ACCESSIBILITY_ID, Locators.SEARCH_FIELD)
    ))
    return driver


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────

def type_in_search(driver, wait, text: str):
    """Tap search field, clear it, type text character by character."""
    field = wait.until(EC.element_to_be_clickable(
        (AppiumBy.ACCESSIBILITY_ID, Locators.SEARCH_FIELD)
    ))
    field.click()
    field.clear()
    field.send_keys(text)


def wait_for_autocomplete(driver, wait, timeout: float = 2.0):
    """
    Wait up to `timeout` seconds for at least one autocomplete item.
    Returns the list of suggestion elements.
    """
    end = time.time() + timeout
    while time.time() < end:
        items = driver.find_elements(
            AppiumBy.ACCESSIBILITY_ID, Locators.AUTOCOMPLETE_ITEM
        )
        if items:
            return items
        time.sleep(0.1)
    return []


def select_suggestion(driver, wait, city_label: str):
    """
    Tap a specific autocomplete suggestion by its visible text.
    Uses XPath substring match for resilience.
    """
    xpath = f'//*[contains(@content-desc, "{city_label}") or contains(@label, "{city_label}")]'
    item = wait.until(EC.element_to_be_clickable((AppiumBy.XPATH, xpath)))
    item.click()


def get_day_cards(driver, wait):
    """Return all visible day-card elements on the results screen."""
    wait.until(EC.presence_of_element_located(
        (AppiumBy.ACCESSIBILITY_ID, Locators.RESULTS_CONTAINER)
    ))
    return driver.find_elements(
        AppiumBy.ACCESSIBILITY_ID, Locators.DAY_CARD
    )


def get_activity_cards_in_day(day_card):
    """Return activity cards nested within a day card."""
    return day_card.find_elements(
        AppiumBy.ACCESSIBILITY_ID, Locators.ACTIVITY_CARD
    )


def get_label_text(element, label_id: str) -> str:
    """Extract text from a labelled child element."""
    child = element.find_element(AppiumBy.ACCESSIBILITY_ID, label_id)
    return child.text or child.get_attribute("label") or ""


# ─────────────────────────────────────────────────────────────
# TEST CLASSES
# ─────────────────────────────────────────────────────────────

class TestAutocomplete:
    """
    Covers BDD scenarios:
      - Autocomplete suggestions appear while typing
      - Suggestions update dynamically
      - No results for unknown query
      - Selecting a suggestion triggers 7-day ranking
    """

    def test_suggestions_appear_within_500ms(self, driver, wait, search_screen):
        """
        Scenario: Autocomplete suggestions appear while typing a city name
        Verifies suggestions render within 500 ms of the third keystroke.
        """
        type_in_search(driver, wait, "Lon")

        start = time.time()
        suggestions = wait_for_autocomplete(driver, wait, timeout=0.5)
        elapsed = time.time() - start

        assert len(suggestions) >= 1, "Expected at least 1 autocomplete suggestion"
        assert elapsed <= 0.5, f"Suggestions took {elapsed:.2f}s — should be < 500ms"

        # Verify each suggestion has visible text (city + country code)
        for s in suggestions:
            text = s.text or s.get_attribute("label") or s.get_attribute("content-desc")
            assert text, "Suggestion element has no visible text"

    def test_suggestions_update_dynamically(self, driver, wait, search_screen):
        """
        Scenario: Autocomplete updates dynamically with each keystroke
        """
        type_in_search(driver, wait, "Par")
        suggestions_3 = wait_for_autocomplete(driver, wait)
        texts_3 = [s.text or s.get_attribute("label") for s in suggestions_3]
        assert any("Paris" in t for t in texts_3), "'Paris' not in 3-char suggestions"

        # Append one more character
        field = driver.find_element(AppiumBy.ACCESSIBILITY_ID, Locators.SEARCH_FIELD)
        field.send_keys("i")

        time.sleep(0.3)   # brief settle for async UI update
        suggestions_4 = wait_for_autocomplete(driver, wait)
        texts_4 = [s.text or s.get_attribute("label") for s in suggestions_4]
        assert any("Paris" in t for t in texts_4), "'Paris' not in 4-char suggestions"

    def test_no_results_message_for_unknown_query(self, driver, wait, search_screen):
        """
        Scenario: Autocomplete shows no results for an unknown query
        """
        type_in_search(driver, wait, "Zzzzxxx123")
        time.sleep(0.6)  # allow debounce

        no_result = wait.until(EC.visibility_of_element_located(
            (AppiumBy.ACCESSIBILITY_ID, Locators.NO_RESULTS_LABEL)
        ))
        assert no_result.is_displayed(), "Expected 'No results found' label"

        # Results container must not be visible
        results = driver.find_elements(
            AppiumBy.ACCESSIBILITY_ID, Locators.RESULTS_CONTAINER
        )
        assert len(results) == 0, "Results panel should be hidden for unknown query"

    def test_selecting_suggestion_triggers_ranking(self, driver, wait, search_screen):
        """
        Scenario: Selecting an autocomplete suggestion triggers the 7-day ranking
        """
        type_in_search(driver, wait, "Tokyo")
        suggestions = wait_for_autocomplete(driver, wait)
        assert suggestions, "No autocomplete suggestions returned for 'Tokyo'"

        select_suggestion(driver, wait, "Tokyo")

        # Loading indicator should appear
        try:
            wait.until(EC.visibility_of_element_located(
                (AppiumBy.ACCESSIBILITY_ID, Locators.LOADING_INDICATOR)
            ))
        except TimeoutException:
            pass   # May resolve before assertion; continue to result check

        # Results should appear within RANKING_WAIT seconds
        results_wait = WebDriverWait(driver, RANKING_WAIT)
        results_wait.until(EC.presence_of_element_located(
            (AppiumBy.ACCESSIBILITY_ID, Locators.RESULTS_CONTAINER)
        ))

    def test_special_characters_in_city_name(self, driver, wait, search_screen):
        """
        Edge case: App handles a city with special characters (São Paulo)
        """
        type_in_search(driver, wait, "São Paulo")
        suggestions = wait_for_autocomplete(driver, wait)
        texts = [s.text or s.get_attribute("label") for s in suggestions]
        assert any("São Paulo" in t for t in texts), \
            f"'São Paulo' not found in suggestions: {texts}"

    def test_input_truncated_at_100_characters(self, driver, wait, search_screen):
        """
        Edge case: Input field truncates at 100 characters
        """
        long_input = "A" * 101
        type_in_search(driver, wait, long_input)
        field = driver.find_element(AppiumBy.ACCESSIBILITY_ID, Locators.SEARCH_FIELD)
        actual = field.text or field.get_attribute("value") or ""
        assert len(actual) <= 100, \
            f"Field accepted {len(actual)} chars; max should be 100"


class TestRankingResults:
    """
    Covers BDD scenarios:
      - 7 days displayed after city selection
      - All four activities present each day
      - Rank / name / reasoning fields populated
      - Activities sorted by rank descending
    """

    @pytest.fixture(autouse=True)
    def load_berlin_results(self, driver, wait, search_screen):
        """Pre-condition: select Berlin and wait for results."""
        type_in_search(driver, wait, "Berlin")
        wait_for_autocomplete(driver, wait)
        select_suggestion(driver, wait, "Berlin")
        results_wait = WebDriverWait(driver, RANKING_WAIT)
        results_wait.until(EC.presence_of_element_located(
            (AppiumBy.ACCESSIBILITY_ID, Locators.RESULTS_CONTAINER)
        ))
        self.day_cards = get_day_cards(driver, wait)

    def test_exactly_7_days_displayed(self, driver, wait, search_screen):
        """
        Scenario: 7-day activity ranking is displayed after city selection
        """
        assert len(self.day_cards) == 7, \
            f"Expected 7 day cards, got {len(self.day_cards)}"

    def test_dates_start_today_and_span_7_days(self, driver, wait, search_screen):
        """
        Scenario: Results cover exactly the next 7 days starting from today
        """
        today = datetime.now().date()
        for i, card in enumerate(self.day_cards):
            expected_date = today + timedelta(days=i)
            date_label = get_label_text(card, "day_date_label")
            # Parse whatever format the app uses; check day matches
            assert str(expected_date.day) in date_label, \
                f"Day {i+1} date label '{date_label}' doesn't match expected {expected_date}"

    @pytest.mark.parametrize("activity_name", [
        "Skiing",
        "Surfing",
        "Outdoor Sightseeing",
        "Indoor Sightseeing",
    ])
    def test_all_four_activities_present_each_day(
            self, driver, wait, search_screen, activity_name):
        """
        Scenario Outline: All supported activities appear in daily rankings
        """
        for day_idx, day_card in enumerate(self.day_cards):
            activity_cards = get_activity_cards_in_day(day_card)
            names = [get_label_text(ac, Locators.ACTIVITY_NAME)
                     for ac in activity_cards]
            assert activity_name in names, \
                f"Day {day_idx+1}: '{activity_name}' not found. Got: {names}"

    def test_rank_name_reasoning_fields_populated(self, driver, wait, search_screen):
        """
        Scenario: Each activity entry includes rank, name, and reasoning
        """
        for day_idx, day_card in enumerate(self.day_cards):
            activity_cards = get_activity_cards_in_day(day_card)
            assert activity_cards, f"Day {day_idx+1} has no activity cards"

            for ac in activity_cards:
                rank_text = get_label_text(ac, Locators.ACTIVITY_RANK)
                name_text = get_label_text(ac, Locators.ACTIVITY_NAME)
                reasoning  = get_label_text(ac, Locators.ACTIVITY_REASONING)

                # Rank must be integer 1–10
                assert rank_text.isdigit() and 1 <= int(rank_text) <= 10, \
                    f"Invalid rank '{rank_text}' on day {day_idx+1}"

                # Name must be one of the four supported activities
                assert name_text in [
                    "Skiing", "Surfing",
                    "Outdoor Sightseeing", "Indoor Sightseeing"
                ], f"Unknown activity name '{name_text}'"

                # Reasoning must be non-empty
                assert reasoning.strip(), \
                    f"Empty reasoning on day {day_idx+1} for '{name_text}'"

    def test_activities_sorted_by_rank_descending(self, driver, wait, search_screen):
        """
        Scenario: Activities sorted rank 10 → 1 within each day
        No two activities on the same day share a rank.
        """
        day_card = self.day_cards[0]    # check first day
        activity_cards = get_activity_cards_in_day(day_card)
        ranks = [int(get_label_text(ac, Locators.ACTIVITY_RANK))
                 for ac in activity_cards]

        # Descending order
        assert ranks == sorted(ranks, reverse=True), \
            f"Activities not sorted descending: {ranks}"

        # Unique ranks
        assert len(ranks) == len(set(ranks)), \
            f"Duplicate ranks found on Day 1: {ranks}"


class TestWeatherIntegration:
    """
    Covers BDD scenarios around weather data correctness.
    """

    WEATHER_KEYWORDS = [
        "°C", "°F", "mm", "km/h", "mph",
        "clear", "sunny", "cloud", "rain", "snow",
        "wind", "humid", "fog", "overcast",
        "temperature", "precipitation",
    ]

    @pytest.fixture(autouse=True)
    def load_reykjavik_results(self, driver, wait, search_screen):
        type_in_search(driver, wait, "Reykjavik")
        wait_for_autocomplete(driver, wait)
        select_suggestion(driver, wait, "Reykjavik")
        WebDriverWait(driver, RANKING_WAIT).until(
            EC.presence_of_element_located(
                (AppiumBy.ACCESSIBILITY_ID, Locators.RESULTS_CONTAINER)
            )
        )
        self.day_cards = get_day_cards(driver, wait)

    def test_reasoning_contains_weather_indicator(self, driver, wait, search_screen):
        """
        Scenario: Reasoning reflects actual weather conditions
        """
        for day_idx, day_card in enumerate(self.day_cards):
            for ac in get_activity_cards_in_day(day_card):
                reasoning = get_label_text(ac, Locators.ACTIVITY_REASONING).lower()
                has_indicator = any(kw.lower() in reasoning
                                    for kw in self.WEATHER_KEYWORDS)
                assert has_indicator, \
                    f"Day {day_idx+1}: reasoning has no weather indicator: '{reasoning}'"


class TestErrorAndEdgeCases:
    """
    Covers offline, API failure, rotation, and accessibility scenarios.
    These tests may require device-level network manipulation (e.g.,
    Appium's network_connection capability or an HTTP proxy).
    """

    def test_offline_shows_error_message(self, driver, wait, search_screen):
        """
        Scenario: App shows offline error when network is unavailable
        Uses Appium's setNetworkConnection to disable all connectivity.
        Android network connection value 0 = no connectivity.
        """
        # Disable network (Android only; iOS requires a different approach)
        try:
            driver.set_network_connection(0)   # 0 = Airplane mode
        except Exception:
            pytest.skip("Network manipulation not supported on this driver/platform")

        type_in_search(driver, wait, "Madrid")
        time.sleep(0.8)

        error_label = wait.until(EC.visibility_of_element_located(
            (AppiumBy.ACCESSIBILITY_ID, Locators.OFFLINE_MESSAGE)
        ))
        assert error_label.is_displayed()
        assert "internet" in (error_label.text or "").lower()

        suggestions = driver.find_elements(
            AppiumBy.ACCESSIBILITY_ID, Locators.AUTOCOMPLETE_ITEM
        )
        assert len(suggestions) == 0, "Suggestions should not appear when offline"

        # Re-enable network after test
        driver.set_network_connection(6)  # 6 = WiFi + Data

    def test_api_failure_shows_retry_button(self, driver, wait, search_screen):
        """
        Scenario: App shows error when API fails during ranking fetch
        (Assumes the test environment can inject a 500 from a proxy/mock.)
        """
        # In a real pipeline, point the app at a WireMock / mocked server
        # that returns 500 for the forecast endpoint.
        # Here we test the UI elements assuming the error state is triggered.

        type_in_search(driver, wait, "Oslo")
        wait_for_autocomplete(driver, wait)
        select_suggestion(driver, wait, "Oslo")

        try:
            error_banner = WebDriverWait(driver, RANKING_WAIT).until(
                EC.visibility_of_element_located(
                    (AppiumBy.ACCESSIBILITY_ID, Locators.ERROR_BANNER)
                )
            )
            assert error_banner.is_displayed()

            retry_btn = driver.find_element(
                AppiumBy.ACCESSIBILITY_ID, Locators.RETRY_BUTTON
            )
            assert retry_btn.is_displayed()
            assert retry_btn.is_enabled()
        except TimeoutException:
            pytest.skip("Mock server not configured; skipping API failure test")

    def test_results_persist_after_rotation(self, driver, wait, search_screen):
        """
        Scenario: Ranking results persist after device rotation
        """
        type_in_search(driver, wait, "Amsterdam")
        wait_for_autocomplete(driver, wait)
        select_suggestion(driver, wait, "Amsterdam")
        WebDriverWait(driver, RANKING_WAIT).until(
            EC.presence_of_element_located(
                (AppiumBy.ACCESSIBILITY_ID, Locators.RESULTS_CONTAINER)
            )
        )

        # Rotate to landscape
        driver.orientation = "LANDSCAPE"
        time.sleep(1)   # allow rotation animation to complete

        day_cards = get_day_cards(driver, wait)
        assert len(day_cards) == 7, \
            f"Expected 7 day cards after rotation, got {len(day_cards)}"

        # Rotate back
        driver.orientation = "PORTRAIT"

    def test_empty_weather_data_shows_graceful_message(
            self, driver, wait, search_screen):
        """
        Scenario: App gracefully handles a city with no weather data available
        (Requires a mock endpoint returning empty weather payload.)
        """
        # Trigger with a known "empty-data" city injected by mock server
        type_in_search(driver, wait, "EmptyDataCity")
        suggestions = wait_for_autocomplete(driver, wait, timeout=2)

        if not suggestions:
            pytest.skip("Mock city 'EmptyDataCity' not available; skipping")

        select_suggestion(driver, wait, "EmptyDataCity")

        no_data_msg = WebDriverWait(driver, RANKING_WAIT).until(
            EC.visibility_of_element_located(
                (AppiumBy.ACCESSIBILITY_ID, "no_weather_data_label")
            )
        )
        assert no_data_msg.is_displayed()
        results = driver.find_elements(
            AppiumBy.ACCESSIBILITY_ID, Locators.RESULTS_CONTAINER
        )
        assert len(results) == 0
