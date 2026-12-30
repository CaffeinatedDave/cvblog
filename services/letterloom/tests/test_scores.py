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

    def read(self, day, player):
        return self.players.get(player), self.state

    def day_scores(self, day):
        self.bootstrap_reads += 1
        return list(self.players.values())

    def write(self, score, previous, state, old_state):
        if self.read(score["date"], score["player"]) != (previous, old_state):
            raise scores.ScoreConflict()
        self.players[score["player"]] = score
        self.state = state
        self.writes += 1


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
        def write_once_conflicting(score, previous, state, old_state):
            if self.store.state is None:
                with patch.object(self.store, "write", write):
                    scores.save_score(self.store, DAY, score["player"], score["displayName"], RACK, {"CAT"}, {"CAT": 8})
            write(score, previous, state, old_state)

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
