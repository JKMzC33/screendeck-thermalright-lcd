import pytest

from screendeck.render.theme import list_themes, load_theme
from screendeck.render.validate import validate_theme


@pytest.mark.parametrize("theme_id", [t["id"] for t in list_themes()])
def test_bundled_theme_is_clean(theme_id):
    assert validate_theme(load_theme(theme_id)) == []


def test_validator_catches_broken_widget():
    from screendeck.render.theme import Theme
    theme = Theme({"id": "x", "screens": [{"id": "s", "widgets": [
        {"type": "text", "text": "hi", "x": 0.9, "y": 0, "w": 0.4, "h": 0.1},
    ]}]})
    issues = validate_theme(theme)
    assert any("overflows horizontally" in issue for issue in issues)


def test_theme_id_cannot_escape_the_directory():
    from screendeck.render.theme import ThemeError, load_theme
    with pytest.raises(ThemeError):
        load_theme("../../etc/passwd")
