"""The three test scenarios of the brief, run against the real trained models."""
import json
import math

import pytest

from src.config import CATEGORIES, ROOT, WEIGHTS_DIR

if not (WEIGHTS_DIR / "app_settings.json").exists():
    pytest.skip("models not trained yet", allow_module_level=True)

from app.app import create_app  # noqa: E402

# A cat: round head and two ears, no face yet
ANGLES = [i * math.pi / 30 for i in range(61)]
HEAD = [[128 + 70 * math.cos(a) for a in ANGLES], [150 + 60 * math.sin(a) for a in ANGLES]]
CAT = [HEAD, [[70, 65, 100], [115, 50, 95]], [[156, 190, 187], [95, 50, 115]]]
CIRCLE = [HEAD]


@pytest.fixture(scope="module")
def client():
    return create_app().test_client()


def post(client, strokes, **extra):
    return client.post("/api/complete", json={"strokes": strokes, **extra})


def check_choices(body):
    assert len(body["choices"]) == 3
    assert len({c["category"] for c in body["choices"]}) == 3
    probabilities = [c["prob"] for c in body["choices"]]
    assert probabilities == sorted(probabilities, reverse=True)
    assert all(c["category"] in CATEGORIES and c["ai_strokes"] for c in body["choices"])
    assert isinstance(body["unsure"], bool)


def test_home_page(client):
    page = client.get("/").text
    assert "dist/app.js" in page and all(category in page for category in CATEGORIES)
    assert b"Finish it!" in client.get("/static/dist/app.js").data
    assert client.get("/static/dist/app.css").status_code == 200
    # installable as an app: the page links a manifest whose icons all exist
    assert "pwa/manifest.webmanifest" in page
    manifest = client.get("/static/pwa/manifest.webmanifest").get_json(force=True)
    assert manifest["display"] == "standalone"
    assert all(client.get(icon["src"]).status_code == 200 for icon in manifest["icons"])


def test_every_starter_doodle_is_recognised(client):
    starters = json.loads((ROOT / "frontend" / "src" / "data" / "starters.json").read_text())
    assert list(starters) == CATEGORIES
    for category, strokes in starters.items():
        assert post(client, strokes).get_json()["choices"][0]["category"] == category


def test_normal_input(client):
    body = post(client, CAT).get_json()
    check_choices(body)
    assert body["choices"][0]["category"] == "cat"


def test_challenging_input_only_a_circle(client):
    check_choices(post(client, CIRCLE).get_json())


def test_seed_controls_the_result(client):
    first = post(client, CAT, seed=1).get_json()
    assert first == post(client, CAT, seed=1).get_json()
    assert first["choices"][0]["ai_strokes"] != post(client, CAT, seed=2).get_json()["choices"][0]["ai_strokes"]


@pytest.mark.parametrize("strokes", [
    [],                                        # blank page
    [[[100], [100]]],                          # a single dot
    [[[10, 20], [10, 20]]],                    # one tiny line
    "cat",                                     # not a drawing
    [[[1, 2, 3], [1, 2]]],                     # x and y do not match
    [[["a", "b"], [1, 2]]],                    # not numbers
    [[[0, 900], [0, 900]]],                    # outside the page
    [[[], []]],                                # empty stroke
    [None],
])
def test_invalid_input_gives_a_clear_message(client, strokes):
    response = post(client, strokes)
    assert response.status_code == 400
    assert len(response.get_json()["error"]) > 15


def test_broken_request(client):
    response = client.post("/api/complete", data="not json", content_type="text/plain")
    assert response.status_code == 400 and "error" in response.get_json()


@pytest.mark.parametrize("seed", ["x", -1, 1.5, True])
def test_invalid_seed(client, seed):
    assert post(client, CAT, seed=seed).status_code == 400


def test_not_a_number(client):
    raw = '{"strokes": [[[NaN, 10], [10, 20]]]}'
    assert client.post("/api/complete", data=raw, content_type="application/json").status_code == 400


def test_live_guess(client):
    body = client.post("/api/guess", json={"strokes": CAT}).get_json()
    assert body["category"] == "cat" and 0 < body["prob"] <= 1
    assert client.post("/api/guess", json={"strokes": [[[1, 2], [1, 2]]]}).status_code == 400   # too little
