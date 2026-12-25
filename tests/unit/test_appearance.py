"""The remembered System / Light / Dark choice."""
import pytest

from ui import appearance


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    path = tmp_path / "cache" / "appearance"
    monkeypatch.setattr(appearance, "STORE", path)
    return path


def test_nothing_saved_means_system():
    assert appearance.preference() == "system"


@pytest.mark.parametrize("choice", appearance.PREFERENCES)
def test_a_choice_is_saved_and_read_back(choice):
    appearance.save_preference(choice)
    assert appearance.preference() == choice


@pytest.mark.parametrize("content", [b"", b"sepia", b"\xff\xfe\x00"])
def test_an_unreadable_choice_falls_back_to_system(store, content):
    store.parent.mkdir(parents=True)
    store.write_bytes(content)
    assert appearance.preference() == "system"


def test_an_unknown_choice_is_not_saved(store):
    with pytest.raises(ValueError):
        appearance.save_preference("sepia")
    assert not store.exists()


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_system_follows_the_operating_system(monkeypatch, mode):
    monkeypatch.setattr(appearance, "system_mode", lambda: mode)
    assert appearance.resolved_mode() == mode


def test_an_explicit_choice_beats_the_operating_system(monkeypatch):
    monkeypatch.setattr(appearance, "system_mode", lambda: "light")
    appearance.save_preference("dark")
    assert appearance.resolved_mode() == "dark"
