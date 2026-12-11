from pathlib import Path

from PIL import Image

from screendeck.cli import main


def test_preview_writes_image(tmp_path):
    out = tmp_path / "preview.png"
    assert main(["preview", "--theme", "matrix", "--size", "960x231", "-o", str(out)]) == 0
    with Image.open(out) as image:
        assert image.size == (960, 231)


def test_simulate_writes_every_screen(tmp_path):
    assert main(["simulate", "-o", str(tmp_path), "--size", "480x120"]) == 0
    frames = sorted(Path(tmp_path).glob("*.png"))
    assert len(frames) >= 4
    with Image.open(frames[0]) as image:
        assert image.size == (480, 120)


def test_themes_lists_bundled():
    assert main(["themes"]) == 0


def test_init_creates_config(tmp_path):
    path = tmp_path / "config.json"
    assert main(["init", "-o", str(path)]) == 0
    assert path.is_file()
    assert "device" in path.read_text()


def test_bad_theme_is_a_clean_error(tmp_path, capsys):
    assert main(["preview", "--theme", "nope", "-o", str(tmp_path / "x.png")]) == 2
    assert "not found" in capsys.readouterr().err
