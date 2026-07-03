from main import main
from app.gui import theme
from app.gui.settings_view import SettingsView


def test_smoke_test_cli_runs_without_mainloop():
    assert main(["--smoke-test"]) == 0


def test_theme_supports_light_and_dark_modes():
    original = theme.CURRENT_APPEARANCE_MODE
    try:
        assert theme.DEFAULT_APPEARANCE_MODE == "light"
        assert hasattr(SettingsView, "_appearance_card")
        assert theme.setup_theme("dark") == "dark"
        assert theme.APP_BG == "#050B08"
        assert theme.status_style("complete")[1] == "#A7F0C8"
        assert theme.setup_theme("light") == "light"
        assert theme.APP_BG == "#F5FBF7"
    finally:
        theme.setup_theme(original)


def test_unknown_theme_mode_falls_back_to_light():
    assert theme.DEFAULT_APPEARANCE_MODE == "light"
    assert theme.normalized_appearance_mode("moonlight") == "light"
