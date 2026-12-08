import pygame

from skillissue95.ui.fx import Effects


def test_floating_trust_points_move_up_fade_and_expire() -> None:
    pygame.font.init()
    effects = Effects()
    effects.float_text(100, 200, "+0.15 TRUST")

    effects.update(0.5)

    assert effects.floating_texts[0].y == 176
    assert effects.floating_texts[0].age == 0.5
    effects.draw(pygame.Surface((300, 300)))
    effects.update(1.4)
    assert effects.floating_texts == []
