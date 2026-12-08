from __future__ import annotations

import pygame

FACE = (192, 192, 192)
SHADOW = (128, 128, 128)
DARK = (64, 64, 64)
HIGHLIGHT = (255, 255, 255)
BLACK = (0, 0, 0)
NAVY = (0, 0, 128)
BLUE = (16, 132, 208)
TEAL = (0, 128, 128)
OLIVE = (128, 128, 0)
MAROON = (128, 0, 0)
WHITE = (255, 255, 255)
VGA = (0, 0, 128, 128, 128, 128, 0, 128, 128)


def font(size: int, bold: bool = False, mono: bool = False) -> pygame.font.Font:
    return pygame.font.SysFont("Courier New" if mono else "microsoftsansserif", size, bold=bold)


def draw_bevel(surface: pygame.Surface, rect: pygame.Rect, raised: bool = True) -> None:
    top, bottom = (HIGHLIGHT, SHADOW) if raised else (SHADOW, HIGHLIGHT)
    pygame.draw.line(surface, top, rect.topleft, (rect.right - 1, rect.top), 2)
    pygame.draw.line(surface, top, rect.topleft, (rect.left, rect.bottom - 1), 2)
    pygame.draw.line(surface, bottom, (rect.left + 1, rect.bottom - 1),
                     (rect.right - 1, rect.bottom - 1), 2)
    pygame.draw.line(surface, bottom, (rect.right - 1, rect.top + 1),
                     (rect.right - 1, rect.bottom - 1), 2)


def draw_window(surface: pygame.Surface, rect: pygame.Rect, title: str,
                title_color: tuple[int, int, int] = NAVY) -> None:
    pygame.draw.rect(surface, FACE, rect)
    draw_bevel(surface, rect)
    title_rect = pygame.Rect(rect.x + 3, rect.y + 3, rect.width - 6, 22)
    pygame.draw.rect(surface, title_color, title_rect)
    title_text = font(14, bold=True).render(title, False, WHITE)
    surface.blit(title_text, (title_rect.x + 6, title_rect.y + 3))
    for offset in (0, 1):
        pygame.draw.rect(surface, FACE, (rect.right - 25 + offset, rect.y + 6 + offset, 14, 14))
    draw_bevel(surface, pygame.Rect(rect.right - 25, rect.y + 6, 14, 14))
    pygame.draw.line(surface, BLACK, (rect.right - 22, rect.y + 10),
                     (rect.right - 14, rect.y + 18), 2)
    pygame.draw.line(surface, BLACK, (rect.right - 14, rect.y + 10),
                     (rect.right - 22, rect.y + 18), 2)
