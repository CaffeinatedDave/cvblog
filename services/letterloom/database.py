"""Reuse one DynamoDB client per Lambda environment."""

import logging
from functools import cache
from time import perf_counter

logger = logging.getLogger(__name__)


@cache
def dynamodb_client():
    started = perf_counter()
    from botocore.session import get_session

    client = get_session().create_client("dynamodb")
    elapsed = perf_counter() - started
    if elapsed >= 0.25:
        logger.warning("DynamoDB client initialization: %.0f ms", elapsed * 1000)
    return client
