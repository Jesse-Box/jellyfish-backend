import os
import sys

import pytest
import sentry_sdk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.app import jellyfish


@pytest.fixture(autouse=True)
def silence_sentry():
    sentry_sdk.init(dsn=None)


@pytest.fixture
def client():
    jellyfish.config.update(TESTING=True)
    return jellyfish.test_client()


@pytest.fixture
def post_colors(client):
    def _post(foreground, background="#ffffff"):
        return client.post(
            "/api/colors/",
            json={"backgroundColor": background, "foregroundColor": foreground},
        )

    return _post
