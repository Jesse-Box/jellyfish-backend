import random

import pytest

from src.colors import blend_channel, find_best_rgba_match

SAMPLE_SEED = 20261223
SAMPLE_SIZE = 400

BACKGROUNDS = [
    (255, 255, 255),
    (0, 0, 0),
    (128, 128, 128),
    (18, 52, 86),
    (247, 247, 255),
]


def sampled_targets():
    rng = random.Random(SAMPLE_SEED)
    return [
        (rng.randrange(256), rng.randrange(256), rng.randrange(256))
        for _ in range(SAMPLE_SIZE)
    ]


def test_sample_is_deterministic():
    assert sampled_targets() == sampled_targets()
    assert len(sampled_targets()) >= 200


@pytest.mark.parametrize(
    "background", BACKGROUNDS, ids=[str(background) for background in BACKGROUNDS]
)
def test_every_sampled_color_reconstructs_exactly(background):
    inexact = []

    for target in sampled_targets():
        r, g, b, alpha = find_best_rgba_match(target, background)
        blended = tuple(
            blend_channel(background[index], channel, alpha)
            for index, channel in enumerate((r, g, b))
        )
        if blended != target:
            inexact.append(
                {"target": target, "match": (r, g, b, alpha), "blended": blended}
            )

    assert inexact == [], (
        f"{len(inexact)}/{SAMPLE_SIZE} sampled colours did not reconstruct "
        f"against background {background}; first failures: {inexact[:5]}"
    )


@pytest.mark.parametrize(
    "background", BACKGROUNDS, ids=[str(background) for background in BACKGROUNDS]
)
def test_returned_channels_stay_in_range(background):
    for target in sampled_targets():
        r, g, b, alpha = find_best_rgba_match(target, background)
        for channel in (r, g, b):
            assert isinstance(channel, int)
            assert 0 <= channel <= 255
        assert 0 < alpha <= 1


def test_channel_value_255_is_reachable():
    reached = {
        channel
        for target in sampled_targets()
        for channel in find_best_rgba_match(target, (255, 255, 255))[:3]
    }

    assert 255 in reached


def test_full_opacity_target_is_returned_unchanged():
    target = (255, 0, 0)

    assert find_best_rgba_match(target, (255, 255, 255)) == [255, 0, 0, 1]


def test_alpha_is_the_most_transparent_exact_solution():
    target = (128, 128, 128)
    background = (255, 255, 255)

    r, g, b, alpha = find_best_rgba_match(target, background)

    assert (r, g, b) == (0, 0, 0)
    assert alpha == 0.5

    lower_alphas = [step / 100 for step in range(1, 50)]
    for candidate_alpha in lower_alphas:
        exact = [
            value
            for value in range(256)
            if blend_channel(background[0], value, candidate_alpha) == target[0]
        ]
        assert not exact, (
            f"alpha {candidate_alpha} also reproduces the target, "
            f"so {alpha} is not the most transparent exact solution"
        )
