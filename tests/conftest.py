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
    from src.parsers import detect_format, normalize_format

    def _post(foreground, background="#ffffff", color_format=None):
        if color_format is None:
            first = foreground[0] if isinstance(foreground, list) else foreground
            color_format = normalize_format(detect_format(first))

        return client.post(
            "/api/colors/",
            json={
                "colorFormat": color_format,
                "backgroundColor": background,
                "foregroundColor": foreground,
            },
        )

    return _post
