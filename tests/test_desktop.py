from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from skillissue95.physics import World
from skillissue95.ui.desktop import Desktop
from skillissue95.ui.widgets import TextInput


def test_wallpaper_is_cached_and_desktop_menu_changes_mode() -> None:
    pygame.init()
    screen = pygame.display.set_mode((1024, 720))
    desktop = Desktop(1024, 720)
    world = World(1024, 720)
    assert desktop.wallpaper_source is not None
    assert desktop.wallpaper_cache.get_size() == (1024, 682)
    assert desktop.background_mode == "Stretch"

    def click(button: int, pos: tuple[int, int]) -> bool:
        event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=pos)
        return desktop.handle_menu_event(event, world, "desktop")

    assert click(3, (100, 100))  # Open desktop context menu.
    assert click(1, (100, 100))  # Properties.
    assert click(1, (260, 100))  # Background.
    assert click(1, (440, 128))  # Tile.
    assert desktop.background_mode == "Tile"
    assert desktop.wallpaper_cache.get_size() == (1024, 682)
    desktop.set_background_mode("Center")
    assert desktop.background_mode == "Center"

    desktop.start_checking(10.0)
    desktop.update_vibe_dialog(12.99, False)
    assert desktop.vibe_dialog_state == "checking"
    desktop.update_vibe_dialog(13.0, False)
    assert desktop.vibe_dialog_state == "failed"
    assert desktop.failure_text == "Vibe check failed."
    ok_rect = desktop._vibe_dialog_ok_rect()
    event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=ok_rect.center)
    assert desktop.handle_vibe_dialog_event(event, 13.1)
    assert desktop.vibe_dialog_state == "checking"
    assert desktop.check_started == 13.1
    desktop.update_vibe_dialog(13.5, True)
    assert desktop.vibe_dialog_state == "checking"
    desktop.update_vibe_dialog(14.1, True)
    assert desktop.vibe_dialog_state == "unlocked"

    desktop.start_checking(20.0)
    desktop.update_vibe_dialog(22.99, False)
    assert desktop.vibe_dialog_state == "checking"
    desktop.update_vibe_dialog(23.0, False)
    assert desktop.vibe_dialog_state == "failed"
    desktop.update_vibe_dialog(24.99, False)
    assert desktop.vibe_dialog_state == "failed"
    desktop.update_vibe_dialog(25.0, False)
    assert desktop.vibe_dialog_state == "checking"
    assert desktop.check_started == 25.0
    pygame.display.quit()


def test_genuine_smile_dismisses_failed_vibe_dialog_immediately() -> None:
    pygame.init()
    pygame.display.set_mode((1024, 720))
    desktop = Desktop(1024, 720)
    desktop.start_checking(10.0)
    desktop.update_vibe_dialog(13.0, False)
    assert desktop.vibe_dialog_state == "failed"

    desktop.update_vibe_dialog(13.1, True)

    assert desktop.vibe_dialog_state == "unlocked"
    assert desktop.failure_started is None
    assert desktop.failure_text is None
    pygame.display.quit()


def test_interrogation_and_error_dialogs_have_clickable_close_buttons() -> None:
    pygame.init()
    pygame.display.set_mode((1024, 720))
    desktop = Desktop(1024, 720)
    desktop._draw_error_dialog(pygame.Surface((1024, 720)), "RuntimeError: worker boom")

    for state in ("interrogate", "thinking", "error", "accepted", "open"):
        event = pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=desktop.dialog_close_rect(state).center,
        )
        assert desktop.handle_dialog_close_event(event, state)

    pygame.display.quit()


def test_conversation_title_is_the_selected_filename(monkeypatch) -> None:
    pygame.init()
    pygame.display.set_mode((1024, 720))
    desktop = Desktop(1024, 720)
    titles: list[str] = []
    monkeypatch.setattr(
        "skillissue95.ui.desktop.draw_window",
        lambda _surface, _rect, title: titles.append(title),
    )

    desktop._draw_conversation_dialog(
        pygame.Surface((1024, 720)), "interrogate", "report.txt", TextInput(),
        0.0, "report.txt", [], 0, "Turn 1/6 | Trust 0.00", True,
    )

    assert titles == ["Message from report.txt"]
    pygame.display.quit()


def test_acceptance_dialog_delivers_the_file_roast_and_can_be_closed(monkeypatch) -> None:
    pygame.init()
    pygame.display.set_mode((1024, 720))
    desktop = Desktop(1024, 720)
    desktop.acceptance_details = "Scores: Begging 1.00 | Trust +0.250"
    titles: list[str] = []
    messages: list[str] = []
    monkeypatch.setattr(
        "skillissue95.ui.desktop.draw_window",
        lambda _surface, _rect, title: titles.append(title),
    )
    monkeypatch.setattr(
        desktop, "_draw_wrapped",
        lambda _surface, text, *_args, **_kwargs: messages.append(text),
    )

    desktop._draw_acceptance_dialog(pygame.Surface((1024, 720)))
    close = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=desktop.dialog_close_rect("accepted").center,
    )

    assert titles == ["Access Granted"]
    assert messages == [
        "You have successfully pleased a folder. Try not to look so triumphant.",
        "Scores: Begging 1.00 | Trust +0.250",
    ]
    assert desktop.handle_dialog_close_event(close, "accepted")
    pygame.display.quit()


def test_open_dialog_shows_the_file_preview(monkeypatch) -> None:
    pygame.init()
    pygame.display.set_mode((1024, 720))
    desktop = Desktop(1024, 720)
    titles: list[str] = []
    messages: list[str] = []
    monkeypatch.setattr(
        "skillissue95.ui.desktop.draw_window",
        lambda _surface, _rect, title: titles.append(title),
    )
    monkeypatch.setattr(
        desktop, "_draw_wrapped",
        lambda _surface, text, *_args, **_kwargs: messages.append(text),
    )

    desktop._draw_dialog(
        pygame.Surface((1024, 720)), "open", "note.txt", TextInput(),
        "A real sandbox preview.", 0.0, "note.txt",
    )
    close = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, button=1,
        pos=desktop.dialog_close_rect("open").center,
    )

    assert titles == ["Notepad - note.txt"]
    assert messages == ["A real sandbox preview."]
    assert desktop.handle_dialog_close_event(close, "open")
    pygame.display.quit()
