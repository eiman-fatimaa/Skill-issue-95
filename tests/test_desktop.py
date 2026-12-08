from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from skillissue95.physics import World
from skillissue95.ui.desktop import Desktop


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
    desktop.update_vibe_dialog(11.21, False)
    assert desktop.vibe_dialog_state == "failed"
    ok_rect = desktop._vibe_dialog_ok_rect()
    event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=ok_rect.center)
    assert desktop.handle_vibe_dialog_event(event, 11.3)
    assert desktop.vibe_dialog_state == "checking"
    assert desktop.check_started == 11.3
    desktop.update_vibe_dialog(11.4, True)
    assert desktop.vibe_dialog_state == "unlocked"

    desktop.start_checking(20.0)
    desktop.update_vibe_dialog(21.21, False)
    desktop.update_vibe_dialog(24.22, False)
    assert desktop.vibe_dialog_state == "checking"
    assert desktop.check_started == 24.22
    pygame.display.quit()
