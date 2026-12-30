"""Register a generated public name against a private player credential."""

import logging
import os
import secrets
from functools import cache
from hashlib import sha256
from time import perf_counter

from database import dynamodb_client

logger = logging.getLogger(__name__)

ADJECTIVES = (
    "Amber", "Breezy", "Bright", "Brisk", "Calm", "Cheery", "Clever", "Cosy",
    "Curious", "Dapper", "Dewy", "Dizzy", "Drowsy", "Fluffy", "Gentle", "Golden",
    "Happy", "Hasty", "Jolly", "Kind", "Lively", "Lucky", "Merry", "Misty",
    "Nimble", "Pebbly", "Plucky", "Quiet", "Rosy", "Shy", "Silky", "Sleek",
    "Sleepy", "Snowy", "Spry", "Starry", "Sunny", "Swift", "Twinkly", "Witty",
)
NOUNS = (
    "Badger", "Bear", "Bee", "Bison", "Bunny", "Chickadee", "Dolphin", "Dove",
    "Duck", "Falcon", "Finch", "Fox", "Frog", "Gecko", "Hare", "Hedgehog",
    "Heron", "Jay", "Koala", "Lark", "Lemur", "Lynx", "Marten", "Moose",
    "Newt", "Otter", "Owl", "Panda", "Penguin", "Puffin", "Quail", "Robin",
    "Seal", "Shrew", "Sloth", "Sparrow", "Swan", "Tern", "Turtle", "Wren",
)


def generate_name():
    return f"{secrets.choice(ADJECTIVES)} {secrets.choice(NOUNS)} {1000 + secrets.randbelow(9000)}"


def key_for_token(token):
    return "player#" + sha256(token.encode("ascii")).hexdigest()


def register_player(store, token):
    player_key = key_for_token(token)
    for _ in range(8):
        existing_name = store.find_name(player_key)
        if existing_name:
            return existing_name, False
        display_name = generate_name()
        if store.claim_name(player_key, display_name):
            return display_name, True
    existing_name = store.find_name(player_key)
    return (existing_name, False) if existing_name else (None, False)


class DynamoPlayerStore:
    def __init__(self, client, table_name):
        self.client = client
        self.table_name = table_name

    def find_name(self, player_key):
        started = perf_counter()
        response = self.client.get_item(
            TableName=self.table_name,
            Key={"pk": {"S": player_key}},
            ConsistentRead=True,
        )
        elapsed = perf_counter() - started
        if elapsed >= 0.25:
            logger.warning("DynamoDB player lookup: %.0f ms", elapsed * 1000)
        item = response.get("Item")
        return item["displayName"]["S"] if item else None

    def claim_name(self, player_key, display_name):
        # Both keys must be new. A competing write can claim either key.
        items = (
            {"pk": {"S": player_key}, "displayName": {"S": display_name}},
            {"pk": {"S": "name#" + display_name}},
        )
        try:
            self.client.transact_write_items(TransactItems=[
                {"Put": {
                    "TableName": self.table_name,
                    "Item": item,
                    "ConditionExpression": "attribute_not_exists(pk)",
                }}
                for item in items
            ])
        except self.client.exceptions.TransactionCanceledException as error:
            reasons = {reason.get("Code") for reason in error.response.get("CancellationReasons", [])}
            if not reasons or reasons & {"ConditionalCheckFailed", "TransactionConflict"}:
                return False
            raise
        return True


@cache
def player_store():
    return DynamoPlayerStore(dynamodb_client(), os.environ["PLAYERS_TABLE"])
