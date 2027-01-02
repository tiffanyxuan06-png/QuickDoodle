"""Doodle Studio tools: photo to doodle, prompt to doodle and art styles. Gemini is faked, never called."""
import base64
import io
import json

import pytest
from PIL import Image, ImageDraw

from src.config import WEIGHTS_DIR

if not (WEIGHTS_DIR / "app_settings.json").exists():
    pytest.skip("models not trained yet", allow_module_level=True)

from app import studio  # noqa: E402
from app.app import create_app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    return create_app().test_client()


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(studio.requests, "post", lambda *a, **k: pytest.fail("tried to call the real AI"))


def fake_gemini(monkeypatch, parts):
    class Reply:
        ok, status_code = True, 200

        def json(self):
            return {"candidates": [{"content": {"parts": parts}}]}
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(studio.requests, "post", lambda *a, **k: Reply())


def photo_bytes():
    image = Image.new("RGB", (640, 480), "white")       # a face: head, eyes and a smile
    draw = ImageDraw.Draw(image)
    draw.ellipse([170, 60, 470, 420], outline="black", width=8)
    draw.ellipse([240, 170, 280, 210], fill="black")
    draw.ellipse([360, 170, 400, 210], fill="black")
    draw.arc([250, 230, 390, 340], 20, 160, fill="black", width=8)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG")
    return buffer.getvalue()


def send_photo(client, url, data=None, **form):
    files = {"photo": (io.BytesIO(data if data is not None else photo_bytes()), "face.jpg")}
    return client.post(url, data={**files, **form}, content_type="multipart/form-data")


# --------------------------------------------------------- photo to doodle

def test_photo_becomes_strokes(client):
    for detail in ("1", "10"):
        response = send_photo(client, "/api/photo", detail=detail)
        assert response.status_code == 200
        strokes = response.get_json()["strokes"]
        assert strokes and sum(len(xs) for xs, _ in strokes) <= studio.MAX_PHOTO_POINTS
        assert all(0 <= v <= 255 for xs, ys in strokes for v in xs + ys)


def test_more_detail_gives_more_lines():
    image = studio.read_photo(photo_bytes())
    count = lambda strokes: sum(len(xs) for xs, _ in strokes)   # noqa: E731
    assert count(studio.photo_to_strokes(image, 10)) >= count(studio.photo_to_strokes(image, 1))


def test_bad_photos(client):
    assert send_photo(client, "/api/photo", data=b"not a picture").status_code == 400
    assert send_photo(client, "/api/photo", detail="99").status_code == 400
    assert client.post("/api/photo").status_code == 400
    blank = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(blank, "PNG")
    response = send_photo(client, "/api/photo", data=blank.getvalue())
    assert response.status_code == 400 and "lines" in response.get_json()["error"]


# --------------------------------------------------------- prompt to doodle

def test_find_category():
    assert studio.find_category("A Cat wearing a hat") == 1
    assert studio.find_category("two butterflies") == 6
    assert studio.find_category("a dragon") is None


def test_prompt_checks(client):
    assert client.post("/api/prompt", json={"prompt": "  "}).status_code == 400
    assert client.post("/api/prompt", json={"prompt": "x" * 201}).status_code == 400
    assert client.post("/api/prompt", json={}).status_code == 400


def test_prompt_blocks_unsafe_words(client):
    response = client.post("/api/prompt", json={"prompt": "a big gun"})     # no_real_ai fails if Gemini is called
    assert response.status_code == 400 and "friendly" in response.get_json()["error"]
    for bad in ["a shotgun house", "Kill the cat", "a BLOODY fish"]:
        with pytest.raises(studio.StudioError):
            studio.read_prompt({"prompt": bad})
    assert studio.read_prompt({"prompt": "a skilled cat"}) == "a skilled cat"


def test_prompt_without_key_still_uses_our_model(client):
    body = client.post("/api/prompt", json={"prompt": "a happy cat", "seed": 42}).get_json()
    assert body["category"] == "cat" and body["our_strokes"]
    assert body["ai_strokes"] is None and "key" in body["ai_problem"]
    response = client.post("/api/prompt", json={"prompt": "a dragon"})
    assert response.status_code == 503 and "key" in response.get_json()["error"]


def test_prompt_with_ai(client, monkeypatch):
    drawing = {"strokes": [{"x": [10, 300, 50], "y": [-5, 20, 40]},   # off the canvas: clamped
                           {"x": [1, 2], "y": [3]},                   # broken: dropped
                           {"x": [5, True], "y": [5, 6]}]}            # not numbers: dropped
    fake_gemini(monkeypatch, [{"text": json.dumps(drawing)}])
    body = client.post("/api/prompt", json={"prompt": "a dragon"}).get_json()
    assert body["ai_strokes"] == [[[10.0, 255.0, 50.0], [0.0, 20.0, 40.0]]]
    assert body["our_strokes"] is None and body["category"] is None


# --------------------------------------------------------------- art styles

@pytest.mark.parametrize("style", ["pencil", "watercolour", "pop art", "crayon", "pixel art"])
def test_local_art_styles_need_no_key(client, style):
    image = send_photo(client, "/api/style", style=style).get_json()["image"]
    picture = Image.open(io.BytesIO(base64.b64decode(image.split(",", 1)[1])))
    assert picture.mode == "RGB" and min(picture.size) > 100


def test_art_style(client, monkeypatch):
    fake_gemini(monkeypatch, [{"text": "here"}, {"inlineData": {"mimeType": "image/png", "data": "QUJD"}}])
    body = send_photo(client, "/api/style", style="anime").get_json()
    assert body["image"] == "data:image/png;base64,QUJD"
    assert send_photo(client, "/api/style", style="glitter").status_code == 400


def test_art_style_needs_key(client):
    assert send_photo(client, "/api/style", style="anime").status_code == 503


def test_studio_page(client):
    assert client.get("/studio").status_code == 200
