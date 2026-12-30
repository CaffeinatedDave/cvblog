import base64
import json
import unittest
from collections import Counter
from datetime import datetime, timezone
from unittest.mock import patch

import app

SEED = "letterloom-test-seed-for-daily-racks"


def utc(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


class DailyChallengeTests(unittest.TestCase):
    def test_uk_midnight_in_winter_and_summer(self):
        for before, boundary, previous_day, new_day in (
            ("2026-01-01T23:59:59", "2026-01-02T00:00:00", "2026-01-01", "2026-01-02"),
            ("2026-06-01T22:59:59", "2026-06-01T23:00:00", "2026-06-01", "2026-06-02"),
        ):
            with self.subTest(boundary=boundary):
                old = app.current_challenge(utc(before), SEED)
                new = app.current_challenge(utc(boundary), SEED)
                self.assertEqual(old["date"], previous_day)
                self.assertEqual(old["endsAt"], utc(boundary).isoformat())
                self.assertEqual(new["date"], new_day)
                self.assertNotEqual(old["rack"], new["rack"])

    def test_clock_change_days_have_23_and_25_hours(self):
        for start, hours in (("2026-03-29T00:00:00", 23), ("2026-10-24T23:00:00", 25)):
            with self.subTest(start=start):
                challenge = app.current_challenge(utc(start), SEED)
                end = datetime.fromisoformat(challenge["endsAt"])
                self.assertEqual((end - utc(start)).total_seconds(), hours * 3600)

    def test_same_day_is_stable_and_produces_a_balanced_rack(self):
        first = app.current_challenge(utc("2026-06-01T00:00:00"), SEED)
        app.daily_token.cache_clear()
        second = app.current_challenge(utc("2026-06-01T22:00:00"), SEED)
        self.assertEqual(first["rack"], second["rack"])
        payload = base64.urlsafe_b64decode(first["rack"] + "=").decode()
        letters, multipliers = payload[:10], payload[10:]
        self.assertRegex(payload, r"^[A-Z]{10}[123]{10}$")
        self.assertIn(sum(letter in app.VOWELS for letter in letters), (3, 4, 5))
        self.assertLessEqual(max(Counter(letters).values()), 2)
        self.assertLessEqual(multipliers.count("3"), 1)
        self.assertTrue(any(Counter(word) <= Counter(letters) for word in app.eligible_words()))

    def test_daily_rack_uses_the_packaged_seed_catalog_without_loading_the_dictionary(self):
        app.eligible_words.cache_clear()
        app.daily_token.cache_clear()
        with patch.object(app, "dictionary_words", side_effect=AssertionError("GET must only load the catalog")):
            challenge = app.current_challenge(utc("2026-12-30T12:00:00"), SEED)
        self.assertRegex(challenge["rack"], r"^[A-Za-z0-9_-]{27}$")

    def test_handler_ignores_requested_date_and_returns_public_fields_only(self):
        event = {
            "requestContext": {"http": {"method": "GET"}},
            "queryStringParameters": {"date": "2040-01-02"},
        }
        with patch.dict("os.environ", {"DAILY_SEED": SEED}):
            response = app.handler(event, None)
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(response["headers"]["Cache-Control"], "no-store")
        result = json.loads(response["body"])
        self.assertEqual(set(result), {"date", "rack", "endsAt", "serverTime"})
        self.assertEqual(result["date"], datetime.now(app.LONDON).date().isoformat())

    def test_write_requests_are_rejected(self):
        event = {"requestContext": {"http": {"method": "POST"}}}
        self.assertEqual(app.handler(event, None)["statusCode"], 405)
