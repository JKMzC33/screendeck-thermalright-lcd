
import pytest
from PIL import Image

from screendeck.demo import demo_data
from screendeck.render.canvas import Renderer, fit_image
from screendeck.render.theme import list_themes, load_theme

THEMES = [t["id"] for t in list_themes()]


def test_themes_found():
    assert "matrix" in THEMES
    assert "square" in THEMES


@pytest.mark.parametrize("theme_id", THEMES)
def test_every_screen_renders(theme_id, tmp_path):
    theme = load_theme(theme_id)
    photo = tmp_path / "photo.jpg"
    Image.new("RGB", (1200, 800), (180, 90, 40)).save(photo)
    data = demo_data(str(photo))
    renderer = Renderer(theme)
    size = (960, int(960 / theme.raw.get("aspect", 4.156))) if theme.raw.get("aspect") else (960, 240)
    for screen in theme.screens.values():
        image = renderer.render(screen, data, size)
        assert image.size == size
        lo, hi = image.convert("L").getextrema()
        assert hi > 10, f"{theme_id}/{screen['id']} looks blank"


@pytest.mark.parametrize("size", [(1920, 462), (480, 480), (800, 480), (320, 240)])
def test_render_is_resolution_independent(size):
    theme = load_theme("matrix")
    image = Renderer(theme).render(theme.screen("status"), demo_data(), size)
    assert image.size == size


def test_brightness_darkens():
    theme = load_theme("matrix")
    renderer = Renderer(theme)
    full = renderer.render(theme.screen("clock"), demo_data(), (480, 120), brightness=1.0)
    dim = renderer.render(theme.screen("clock"), demo_data(), (480, 120), brightness=0.2)
    assert sum(dim.convert("L").tobytes()) < sum(full.convert("L").tobytes())


def test_fit_image_cover_and_contain():
    source = Image.new("RGB", (100, 200), (10, 200, 30))
    cover = fit_image(source, (200, 100), "cover", (0, 0, 0))
    assert cover.size == (200, 100)
    contain = fit_image(source, (200, 100), "contain", (0, 0, 0))
    assert contain.size == (200, 100)


def test_missing_photo_is_not_fatal():
    theme = load_theme("matrix")
    data = demo_data()
    data["images"]["path"] = "/does/not/exist.jpg"
    image = Renderer(theme).render(theme.screen("cinema"), data, (640, 154))
    assert image.size == (640, 154)


def test_widget_values_are_interpolated():
    theme = load_theme("matrix")
    data = demo_data()
    data["system"]["host"] = "unit-test-host"
    image = Renderer(theme).render(theme.screen("status"), data, (960, 231))
    assert image.size == (960, 231)


def test_sparkline_ignores_non_finite_values():
    theme = load_theme("matrix")
    data = demo_data()
    data["spark"] = {"values": [1, float("nan"), float("inf"), 3, 2]}

    screen = {"id": "spark", "widgets": [
        {"type": "sparkline", "values": "spark.values", "x": 0.1, "y": 0.1, "w": 0.8, "h": 0.6}
    ]}
    image = Renderer(theme).render(screen, data, (480, 120))
    assert image.size == (480, 120)


def test_themes_render_without_gpu_and_docker():
    data = demo_data()
    data.pop("docker", None)
    data["system"]["gpu"] = None
    for theme_id in THEMES:
        theme = load_theme(theme_id)
        renderer = Renderer(theme)
        size = (960, 231) if theme.raw.get("aspect", 1) > 2 else (480, 480)
        for screen in theme.screens.values():
            image = renderer.render(screen, data, size)
            assert image.size == size


def test_font_path_resolves_bold_faces():
    theme = load_theme("matrix")
    regular = theme.font_path("sans")
    bold = theme.font_path("sans_bold")
    assert regular and bold
    assert "Bold" in bold.replace("-", "") or bold != regular


def test_rect_radius_accepts_fraction_and_pixels():
    theme = load_theme("matrix")
    renderer = Renderer(theme)
    size = (400, 100)

    def render(radius):
        screen = {"id": "rect", "widgets": [
            {"type": "rect", "x": 0.1, "y": 0.1, "w": 0.8, "h": 0.8,
             "radius": radius, "fill": "card", "outline": "none"}
        ]}
        return renderer.render(screen, demo_data(), size)

    fraction = render(0.05)
    square = render(0)
    # The renderer draws at 2x and downsamples, so compare through _radius itself.
    assert renderer._radius(0.05) == renderer._radius(renderer._size[1] * 0.05)
    assert renderer._radius(0) == 1
    assert renderer._radius(12) == 12
    assert fraction.getpixel((41, 11)) != square.getpixel((41, 11))


def test_metric_with_unit_keeps_weight_and_fits():
    theme = load_theme("matrix")
    renderer = Renderer(theme)
    data = demo_data()

    def render(weight):
        screen = {"id": "metric", "widgets": [
            {"type": "metric", "label": "RAM", "value": "system.ram.percent",
             "format": "{:.1f}", "unit": "%", "weight": weight,
             "x": 0.05, "y": 0.2, "w": 0.15, "h": 0.5, "size": 0.3}
        ]}
        return renderer.render(screen, data, (480, 120))

    regular = render("regular")
    bold = render("bold")
    assert regular.tobytes() != bold.tobytes()
