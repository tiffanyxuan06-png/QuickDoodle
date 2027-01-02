"""Doodle Studio tools: photo to doodle, prompt to doodle and art styles. Gemini is faked, never called."""
import base64
import io
import tempfile

import pytest
from PIL import Image, ImageDraw

from src.config import CATEGORIES, WEIGHTS_DIR

if not (WEIGHTS_DIR / "app_settings.json").exists():
    pytest.skip("models not trained yet", allow_module_level=True)

from app import line_ai, studio  # noqa: E402
from app.app import create_app  # noqa: E402
from app.svg import svg_to_strokes  # noqa: E402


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

def test_big_photos_stay_in_memory(client, monkeypatch):
    def no_disk(*args, **kwargs):
        pytest.fail("an upload was written to a temporary file")
    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", no_disk)
    monkeypatch.setattr(tempfile, "TemporaryFile", no_disk)
    big = photo_bytes() + b"0" * 2_000_000                # over Flask's 500 KB limit, still a readable JPEG
    assert send_photo(client, "/api/photo", big).status_code == 200
    assert send_photo(client, "/api/style", big, style="pencil").status_code == 200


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
    assert body["ai_strokes"] is None and "online AI is off" in body["ai_problem"]
    response = client.post("/api/prompt", json={"prompt": "a dragon"})
    assert response.status_code == 503 and "online AI is off" in response.get_json()["error"]


@pytest.fixture(scope="module")
def online():
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("OWN_MODEL_ONLY", "1")
        return create_app().test_client()


def test_online_draws_all_nine_things_without_gemini(client, online, monkeypatch):
    assert "data-own-model-only" in online.get("/").text and "data-own-model-only" not in client.get("/").text
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")           # no_real_ai fails if Gemini is called, even with a key
    for category in CATEGORIES:
        body = online.post("/api/prompt", json={"prompt": f"a {category}", "seed": 42}).get_json()
        assert body["category"] == category and body["our_strokes"]
        assert body["ai_strokes"] is None and body["ai_problem"] is None


@pytest.mark.parametrize("idea, category", [("cats", "cat"), ("a CAT", "cat"), ("draw a cat", "cat"), ("kitty", "cat"),
                                            ("two puppies!", "dog"), ("butterflies", "butterfly"), ("a tree.", "tree")])
def test_online_understands_simple_versions(online, idea, category):
    assert online.post("/api/prompt", json={"prompt": idea, "seed": 42}).get_json()["category"] == category


@pytest.mark.parametrize("idea", ["a caterpillar", "a carpet", "a catfish", "a greenhouse", "hotdogs", "a robot waving"])
def test_online_says_what_it_can_draw(online, idea):
    response = online.post("/api/prompt", json={"prompt": idea})
    assert response.status_code == 400
    assert response.get_json()["error"] == ("I can only draw 9 things here: apple, cat, dog, fish, flower, house, "
                                            "butterfly, car and tree. Pick one!")


def test_laptop_word_matching_is_unchanged():
    assert studio.find_category("kitty") is None and studio.find_category("cats") == CATEGORIES.index("cat")


def test_online_asks_to_try_again_when_every_drawing_is_a_scribble(monkeypatch):
    class Scribbler:
        def draw(self, label, seed):
            return None
    monkeypatch.setenv("OWN_MODEL_ONLY", "1")
    response = create_app(completer=Scribbler()).test_client().post("/api/prompt", json={"prompt": "a cat"})
    assert response.status_code == 503 and "Please try again" in response.get_json()["error"]


def test_typed_ideas_are_not_logged(client, online, capfd, caplog):
    caplog.set_level("DEBUG")
    for app in (client, online):
        for idea in ("a cat called Zebedee", "Zebedee the robot", "Zebedee has a gun"):
            app.post("/api/prompt", json={"prompt": idea, "seed": 42})
    out, err = capfd.readouterr()
    assert "zebedee" not in (out + err + caplog.text).lower()


def test_prompt_with_ai(client, monkeypatch):
    drawing = """Here it is: <svg viewBox="0 0 256 256"><!-- plan: body, leg -->
        <circle cx="100" cy="100" r="50"/><path d="M100 150 C100 170 120 170 120 200"/>
        <path d="M 1"/><path d="hello"/><circle cx="5"/><script>bad()</script></svg>"""
    fake_gemini(monkeypatch, [{"text": drawing}])
    body = client.post("/api/prompt", json={"prompt": "a dragon"}).get_json()
    assert len(body["ai_strokes"]) == 2                                # broken shapes are dropped
    assert all(0 <= v <= 255 for xs, ys in body["ai_strokes"] for v in xs + ys)
    assert body["our_strokes"] is None and body["category"] is None


@pytest.mark.parametrize("text", ["", "sorry, no", "<svg></svg>", '<svg><path d="M1 1"/></svg>'])
def test_prompt_ai_sent_no_drawing(client, monkeypatch, text):
    fake_gemini(monkeypatch, [{"text": text}])
    assert client.post("/api/prompt", json={"prompt": "a dragon"}).status_code == 503


def test_svg_shapes():
    path = "M60 140 C60 80 196 80 196 140 S60 200 60 140 Z m10 0 h20 v10 q5 5 10 0 t10 0 A 40 20 0 0 1 140 200 L 10-20.5.5 9"
    strokes = svg_to_strokes(f'<path d="{path}"/><rect width="9" height="5"/><line x2="8"/><polygon points="1,1 5,1 3,4"/>', 256)
    assert len(strokes) == 5
    assert all(len(xs) == len(ys) > 1 and 0 <= min(xs + ys) and max(xs + ys) <= 255 for xs, ys in strokes)


# --------------------------------------------------------------- art styles

@pytest.mark.parametrize("style", ["ai sketch", "pencil", "watercolour", "pop art", "crayon", "pixel art", "cartoon"])
def test_local_art_styles_need_no_key(client, style):
    image = send_photo(client, "/api/style", style=style).get_json()["image"]
    picture = Image.open(io.BytesIO(base64.b64decode(image.split(",", 1)[1])))
    assert picture.mode == "RGB" and min(picture.size) > 100


def test_ai_lines_are_strokes_on_the_canvas(client):
    strokes = send_photo(client, "/api/photo", artist="ai").get_json()["strokes"]
    assert strokes and all(0 <= min(xs + ys) and max(xs + ys) <= 255 for xs, ys in strokes)


def test_unknown_artist(client):
    assert send_photo(client, "/api/photo", artist="robot").status_code == 400


def test_ai_sketch_without_its_weights(client, monkeypatch):
    line_ai.load_network.cache_clear()
    monkeypatch.setattr(line_ai, "WEIGHTS", line_ai.WEIGHTS.with_name("missing.pt"))
    response = send_photo(client, "/api/style", style="ai sketch")
    assert response.status_code == 400 and "other choices still work" in response.get_json()["error"]


@pytest.mark.parametrize("style", ["glitter", "anime"])   # anime was removed: its online AI costs money
def test_unknown_art_style(client, style):
    assert send_photo(client, "/api/style", style=style).status_code == 400


def test_studio_page(client):
    assert client.get("/studio").status_code == 200


def answers(monkeypatch, *replies):
    """Fake Gemini: one reply per call. A number is an error code, a list is a good answer. Returns the models asked."""
    asked, replies = [], list(replies)

    def post(url, **kwargs):
        asked.append(url.split("/models/")[1].split(":")[0])
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply

        class Reply:
            ok = not isinstance(reply, int)
            status_code = 200 if ok else reply

            def json(self):
                return {"candidates": [{"content": {"parts": reply}}]}
        return Reply()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(studio.requests, "post", post)
    monkeypatch.setattr(studio.time, "sleep", lambda seconds: None)
    return asked


GOOD = [{"text": '<svg><path d="M1 1 L50 60 L90 20"/></svg>'}]


@pytest.mark.parametrize("first", [503, 429, 500, 404, studio.requests.Timeout()])
def test_busy_ai_uses_the_backup_model(client, monkeypatch, first):
    asked = answers(monkeypatch, first, GOOD)
    response = client.post("/api/prompt", json={"prompt": "a dragon"})
    assert response.status_code == 200 and response.get_json()["ai_strokes"]
    assert asked == studio.TEXT_MODELS


def test_ai_busy_every_time(client, monkeypatch):
    asked = answers(monkeypatch, 503, 503, 503)
    response = client.post("/api/prompt", json={"prompt": "a dragon"})
    assert response.status_code == 503 and "busy" in response.get_json()["error"] and len(asked) == 3


@pytest.mark.parametrize("reply", [400, 403, studio.requests.ConnectionError()])
def test_wrong_key_or_no_internet_is_not_tried_again(client, monkeypatch, reply):
    asked = answers(monkeypatch, reply)
    assert client.post("/api/prompt", json={"prompt": "a dragon"}).status_code == 503 and len(asked) == 1
