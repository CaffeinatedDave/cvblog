import base64
import json
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import app
import scores

RACK = base64.urlsafe_b64encode(b"CATDOGBEEF1231111111").decode().rstrip("=")
DAY = "2026-12-30"
DAILY = {"date": DAY, "rack": RACK}


class MemoryStore:
    def __init__(self):
        self.players = {}
        self.state = None
        self.writes = 0
        self.bootstrap_reads = 0
        self.attempts = {}

    def read(self, day, player):
        return self.players.get(player), self.state

    def day_scores(self, day):
        self.bootstrap_reads += 1
        return [score for score in self.players.values() if score.get("date") == day]

    def day_state(self, day):
        return self.state if self.state and self.state["date"] == day else {}

    def has_attempt(self, attempt):
        return (attempt["player"], attempt["attemptKey"]) in self.attempts

    def record_attempt(self, attempt):
        self.attempts.setdefault((attempt["player"], attempt["attemptKey"]), attempt)

    def write(self, score, previous, state, old_state, attempt):
        if self.read(score["date"], score["player"]) != (previous, old_state):
            raise scores.ScoreConflict()
        if attempt and self.has_attempt(attempt):
            raise scores.ScoreConflict()
        self.players[score["player"]] = score
        self.state = state
        self.writes += 1
        if attempt:
            self.record_attempt(attempt)


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.player_store = Mock()
        self.player_store.find_name.return_value = "Bright Otter 4281"
        self.store = MemoryStore()
        for context in (
            patch.dict("os.environ", {"DAILY_SEED": "test"}),
            patch("app.current_challenge", return_value=DAILY),
            patch("app.players.player_store", return_value=self.player_store),
            patch("app.scores.score_store", return_value=self.store),
        ):
            context.start()
            self.addCleanup(context.stop)

    def submit(self, words, **extra):
        event = {
            "headers": {"authorization": "Bearer " + "a" * 64},
            "body": json.dumps({**DAILY, "words": words, **extra}),
        }
        response = app.submit_score(event, datetime(2026, 12, 30, tzinfo=timezone.utc))
        return response["statusCode"], json.loads(response["body"])

    def test_past_leaderboard_includes_only_top_100_and_current_player(self):
        day = "2026-12-30"
        current = app.players.key_for_token("a" * 64)
        for index in range(105):
            key = f"player#{index}" if index < 104 else current
            points = 50 if index < 103 else 10
            self.store.players[key] = {
                "date": day, "rack": RACK, "player": key, "displayName": f"Player {index:03}",
                "bestScore": points, "wordsFound": 1,
            }
        self.store.state = {"date": day, "rack": RACK, "possibleWords": 321}
        event = {"queryStringParameters": {"date": day}, "headers": {"authorization": "Bearer " + "a" * 64}}
        now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        response = app.past_leaderboard(event, now)
        payload = json.loads(response["body"])
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual((payload["totalPlayers"], payload["possibleWords"]), (105, 321))
        self.assertEqual(len(payload["rows"]), 101)
        self.assertEqual(payload["rows"][99]["displayName"], "Player 099")
        self.assertEqual(payload["rows"][-1], {"rank": 104, "displayName": "Player 104", "bestScore": 10, "wordsFound": 1, "isCurrentPlayer": True})
        self.assertNotIn(current, response["body"])
        event.pop("headers")
        self.assertEqual(len(json.loads(app.past_leaderboard(event, now)["body"])["rows"]), 100)

    def test_leaderboard_accepts_today_in_the_uk_and_rejects_dates_outside_history(self):
        # During BST, 23:30 UTC belongs to the following UK calendar day.
        now = datetime(2027, 7, 1, 23, 30, tzinfo=timezone.utc)
        event = {"queryStringParameters": {"date": "2027-07-03"}}
        self.assertEqual(app.past_leaderboard(event, now)["statusCode"], 400)
        event["queryStringParameters"]["date"] = "2026-12-29"
        self.assertEqual(app.past_leaderboard(event, now)["statusCode"], 400)
        event["queryStringParameters"]["date"] = "2027-07-02"
        payload = json.loads(app.past_leaderboard(event, now)["body"])
        self.assertEqual(payload, {"date": "2027-07-02", "rows": [], "totalPlayers": 0, "possibleWords": 0})

    def test_recalculates_score_and_deduplicates_words(self):
        status, payload = self.submit(["CAT", "CAT", "DOG"], displayName="Other", bestScore=9999)
        self.assertEqual(status, 200)
        self.assertEqual(payload["bestScore"], 13)
        self.assertEqual(payload["wordsFound"], 2)
        self.assertEqual(payload["totalPlayers"], 1)
        self.assertEqual(payload["top"], [{
            "displayName": "Bright Otter 4281", "bestScore": 13, "wordsFound": 2, "rank": 1, "isCurrentPlayer": True,
        }])
        saved = next(iter(self.store.players.values()))
        self.assertEqual(saved["displayName"], "Bright Otter 4281")
        self.assertEqual(saved["words"], ["CAT", "DOG"])

    def test_rejects_words_that_exceed_tile_counts_or_are_absent(self):
        for word in ("DAD", "ACGG", "ZZ"):
            with self.subTest(word=word):
                self.assertEqual(self.submit(["CAT", word])[0], 422)
        self.assertEqual(self.store.writes, 0)

    def test_unregistered_player_and_old_rack_are_rejected(self):
        self.assertEqual(self.submit(["CAT"], date="2026-12-29")[0], 409)
        self.player_store.find_name.return_value = None
        self.assertEqual(self.submit(["CAT"])[0], 403)
        self.assertEqual(self.store.writes, 0)

    def test_concurrent_submissions_keep_all_valid_words(self):
        write = self.store.write
        def write_once_conflicting(score, previous, state, old_state, attempt):
            if self.store.state is None:
                with patch.object(self.store, "write", write):
                    scores.save_score(self.store, DAY, score["player"], score["displayName"], RACK, {"CAT"}, {"CAT": 8})
            write(score, previous, state, old_state, attempt)

        with patch.object(self.store, "write", write_once_conflicting):
            status, payload = self.submit(["DOG"])
        self.assertEqual(status, 200)
        self.assertEqual(payload["bestScore"], 13)
        self.assertEqual(payload["wordsFound"], 2)
        self.assertEqual(payload["totalPlayers"], 1)
        self.assertEqual(self.store.state["histogram"], {"13": {"2": 1}})

    def test_resubmission_cannot_lower_score_or_increment_histogram(self):
        self.submit(["CAT", "DOG"])
        status, payload = self.submit(["DOG"])
        self.assertEqual(status, 200)
        self.assertEqual(payload["wordsFound"], 2)
        self.assertEqual(payload["bestScore"], 13)
        self.assertEqual(self.store.state["histogram"], {"13": {"2": 1}})
        self.assertEqual(self.store.writes, 1)

    def test_attempts_record_timestamp_and_count_even_when_score_is_unchanged(self):
        first = "00000000-0000-4000-8000-000000000001"
        second = "00000000-0000-4000-8000-000000000002"
        self.assertEqual(self.submit(["CAT", "CAT"], attemptId=first)[0], 200)
        self.assertEqual(self.submit(["CAT"], attemptId=first)[0], 200)
        self.assertEqual(self.submit([], attemptId=second, playTimeMs=8000)[0], 200)
        first_row, second_row = self.store.attempts.values()
        self.assertEqual(first_row["attemptKey"], DAY + "#" + first)
        self.assertEqual(first_row["date"], DAY)
        self.assertEqual(first_row["receivedAt"], "2026-12-30T00:00:00.000+00:00")
        self.assertEqual((first_row["eventType"], first_row["wordsFound"]), ("submit", 1))
        self.assertEqual(second_row["wordsFound"], 0)
        self.assertNotIn("playTimeMs", second_row)
        self.assertEqual(self.store.writes, 1)

    def test_reused_attempt_id_cannot_update_score_with_different_words(self):
        attempt = "00000000-0000-4000-8000-000000000001"
        self.assertEqual(self.submit(["CAT"], attemptId=attempt)[0], 200)
        status, payload = self.submit(["CAT", "DOG"], attemptId=attempt)
        self.assertEqual(status, 200)
        self.assertEqual(payload["wordsFound"], 1)
        self.assertEqual(len(self.store.attempts), 1)
        self.assertEqual(self.store.writes, 1)

    def test_malformed_id_and_invalid_words_do_not_create_attempts(self):
        attempt = "00000000-0000-4000-8000-000000000001"
        self.assertEqual(self.submit(["CAT"], attemptId="invalid")[0], 400)
        self.assertEqual(self.submit(["ZZ"], attemptId=attempt)[0], 422)
        self.assertFalse(self.store.attempts)

    def test_first_load_joins_at_zero_and_refreshes_preserve_the_score(self):
        first = "00000000-0000-4000-8000-000000000001"
        second = "00000000-0000-4000-8000-000000000002"
        event = {"headers": {"authorization": "Bearer " + "a" * 64}}

        with patch("app.rack_scores") as answer_set:
            for load_id, minute in ((first, 1), (first, 2), (second, 3)):
                event["body"] = json.dumps({"loadId": load_id})
                response = app.load_puzzle(event, datetime(2026, 12, 30, 0, minute, tzinfo=timezone.utc))
                self.assertEqual(response["statusCode"], 200)
                self.assertEqual(json.loads(response["body"]), {**DAILY, "displayName": "Bright Otter 4281"})
            answer_set.assert_not_called()

        initial, refresh = self.store.attempts.values()
        self.assertEqual(initial["eventType"], "load")
        self.assertEqual(initial["attemptKey"], DAY + "#load#" + first)
        self.assertEqual(initial["receivedAt"], "2026-12-30T00:01:00.000+00:00")
        self.assertEqual(refresh["receivedAt"], "2026-12-30T00:03:00.000+00:00")
        self.assertEqual(self.store.writes, 1)
        self.assertEqual(self.store.state["histogram"], {"0": {"0": 1}})
        self.assertEqual(self.store.state["top"][0]["bestScore"], 0)
        self.assertNotIn("possibleWords", self.store.state)
        self.assertEqual(self.submit(["CAT"], attemptId=first)[0], 200)
        submitted = self.store.attempts[(initial["player"], DAY + "#" + first)]
        self.assertEqual((submitted["eventType"], submitted["wordsFound"]), ("submit", 1))
        event["body"] = json.dumps({"loadId": "00000000-0000-4000-8000-000000000003"})
        self.assertEqual(app.load_puzzle(event, datetime(2026, 12, 30, 0, 5, tzinfo=timezone.utc))["statusCode"], 200)
        self.assertEqual(self.store.state["histogram"], {"8": {"1": 1}})
        self.assertEqual(self.store.writes, 2)

    def test_answer_set_is_reused_within_a_lambda_environment(self):
        app.rack_scores.cache_clear()
        with patch.object(scores, "score_words", wraps=scores.score_words) as calculate:
            self.submit(["CAT"])
            self.submit(["DOG"])
        calculate.assert_called_once()

    def test_top_five_rank_ties_and_histogram_bucket_moves(self):
        playable = {f"word{index}": 10 for index in range(10)}

        def put(index, count):
            return scores.save_score(
                self.store, DAY, f"player#{index}", f"Player {index}", RACK,
                set(list(playable)[:count]), playable,
            )

        for player, count in enumerate((8, 7, 6, 4, 3, 2)):
            put(player, count)
        outside = put(6, 2)
        self.assertEqual([entry["wordsFound"] for entry in outside["top"]], [8, 7, 6, 4, 3])
        self.assertEqual((outside["rank"], outside["higherScoringPlayers"], outside["totalPlayers"]), (6, 5, 7))
        self.assertFalse(any(entry["isCurrentPlayer"] for entry in outside["top"]))
        tied = put(6, 7)
        self.assertEqual([entry["rank"] for entry in tied["top"]], [1, 2, 2, 4, 5])
        self.assertEqual([entry["wordsFound"] for entry in tied["top"]], [8, 7, 7, 6, 4])
        self.assertEqual((tied["rank"], tied["totalPlayers"]), (2, 7))
        self.assertEqual(self.store.state["histogram"], {"10": {"8": 1, "7": 2, "6": 1, "4": 1, "3": 1, "2": 1}})
        self.assertEqual(put(5, 5)["totalPlayers"], 7)
        self.assertNotIn("2", self.store.state["histogram"]["10"])
        self.assertEqual(self.store.bootstrap_reads, 1)

    def test_first_leaderboard_includes_preexisting_scores(self):
        old_score = {
            "date": DAY, "player": "player#old", "displayName": "Calm Robin 4242",
            "rack": RACK, "words": ["CAT", "DOG"], "wordsFound": 2, "bestScore": 13, "revision": 1,
        }
        self.store.players[old_score["player"]] = old_score
        code, payload = self.submit(["CAT"])
        self.assertEqual(code, 200)
        self.assertEqual(payload["rank"], 2)
        self.assertEqual(payload["totalPlayers"], 2)
        self.assertEqual(self.store.state["histogram"], {"13": {"2": 1}, "8": {"1": 1}})

    def test_best_word_takes_priority_and_a_player_can_move_between_score_buckets(self):
        self.player_store.find_name.side_effect = ["Amber Wren 1111", "Bright Otter 4281"]
        event = {"headers": {"authorization": "Bearer " + "b" * 64}, "body": json.dumps({**DAILY, "words": ["CAT", "AT"]})}
        app.submit_score(event, datetime(2026, 12, 30, tzinfo=timezone.utc))
        code, payload = self.submit(["DOG"])
        self.assertEqual(code, 200)
        self.assertEqual([(row["bestScore"], row["wordsFound"]) for row in payload["top"]], [(13, 1), (8, 2)])
        self.player_store.find_name.return_value = "Amber Wren 1111"
        self.player_store.find_name.side_effect = None
        event["body"] = json.dumps({**DAILY, "words": ["DOG"]})
        result = app.submit_score(event, datetime(2026, 12, 30, tzinfo=timezone.utc))
        payload = json.loads(result["body"])
        self.assertEqual(payload["rank"], 1)
        self.assertEqual(payload["totalPlayers"], 2)
        self.assertEqual(self.store.state["histogram"], {"13": {"1": 1, "3": 1}})

    def test_rebuilds_a_words_only_leaderboard_from_existing_scores(self):
        self.submit(["CAT"])
        old_state = self.store.state
        self.store.state = {
            "date": DAY, "player": "leaderboard", "rack": RACK,
            "revision": old_state["revision"], "histogram": {"1": 1}, "top": [],
        }
        status, payload = self.submit(["CAT"])
        self.assertEqual(status, 200)
        self.assertEqual(payload["totalPlayers"], 1)
        self.assertEqual(self.store.state["histogram"], {"8": {"1": 1}})
        self.assertEqual(self.store.state["rankingVersion"], scores.RANKING_VERSION)
        self.assertEqual(self.store.state["revision"], old_state["revision"] + 1)
