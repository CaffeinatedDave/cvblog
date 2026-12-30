import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app
import players


class TransactionCanceled(Exception):
    def __init__(self, code):
        self.response = {"CancellationReasons": [{"Code": code}]}


class PlayerTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.exceptions = SimpleNamespace(TransactionCanceledException=TransactionCanceled)
        self.store = players.DynamoPlayerStore(self.client, "players")
        self.client.get_item.return_value = {}

    def event(self, authorization="Bearer " + "a" * 64):
        return {
            "requestContext": {"http": {"method": "POST"}},
            "rawPath": "/players",
            "headers": {"authorization": authorization},
            "body": json.dumps({"displayName": "Client supplied name"}),
        }

    def test_invalid_credential_does_not_access_the_table(self):
        with patch("players.player_store") as store:
            response = app.handler(self.event("Bearer Bright Otter 4281"), None)
        self.assertEqual(response["statusCode"], 401)
        store.assert_not_called()

    def test_new_player_reserves_generated_name_atomically(self):
        with patch("players.player_store", return_value=self.store):
            response = app.handler(self.event(), None)
        self.assertEqual(response["statusCode"], 201)
        display_name = json.loads(response["body"])["displayName"]
        adjective, noun, number = display_name.split()
        self.assertIn(adjective, players.ADJECTIVES)
        self.assertIn(noun, players.NOUNS)
        self.assertTrue(1000 <= int(number) <= 9999)
        player, name = self.client.transact_write_items.call_args.kwargs["TransactItems"]
        self.assertRegex(player["Put"]["Item"]["pk"]["S"], r"^player#[a-f0-9]{64}$")
        self.assertNotIn("a" * 64, str(player))
        self.assertEqual(name["Put"]["Item"]["pk"]["S"], "name#" + display_name)
        for entry in (player, name):
            self.assertEqual(entry["Put"]["ConditionExpression"], "attribute_not_exists(pk)")
        self.assertEqual(json.loads(response["body"]), {"displayName": display_name})

    def test_retries_return_existing_name_without_writing(self):
        self.client.get_item.return_value = {"Item": {"displayName": {"S": "Bright Otter 4281"}}}
        with patch("players.player_store", return_value=self.store):
            response = app.handler(self.event(), None)
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(json.loads(response["body"]), {"displayName": "Bright Otter 4281"})
        self.client.transact_write_items.assert_not_called()

    def test_name_collision_draws_another_name(self):
        self.client.transact_write_items.side_effect = [TransactionCanceled("ConditionalCheckFailed"), {}]
        with patch("players.generate_name", side_effect=["Bright Otter 4281", "Amber Wren 1492"]):
            name, created = players.register_player(self.store, "a" * 64)
        self.assertEqual((name, created), ("Amber Wren 1492", True))
        self.assertEqual(self.client.transact_write_items.call_count, 2)

    def test_concurrent_registration_returns_the_winning_name(self):
        self.client.get_item.side_effect = [{}, {"Item": {"displayName": {"S": "Bright Otter 4281"}}}]
        self.client.transact_write_items.side_effect = TransactionCanceled("ConditionalCheckFailed")
        self.assertEqual(players.register_player(self.store, "a" * 64), ("Bright Otter 4281", False))
        self.client.transact_write_items.assert_called_once()
