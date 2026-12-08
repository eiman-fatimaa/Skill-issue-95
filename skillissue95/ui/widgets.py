from __future__ import annotations

import pygame

from .theme import BLACK, FACE, NAVY, WHITE, draw_bevel, draw_window, font


class Window:
    def __init__(self, rect: pygame.Rect, title: str, title_color= NAVY) -> None:
        self.rect = pygame.Rect(rect)
        self.title = title
        self.title_color = title_color
        self.dragging = False
        self._offset = (0, 0)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            title_rect = pygame.Rect(self.rect.x + 3, self.rect.y + 3, self.rect.width - 6, 22)
            if title_rect.collidepoint(event.pos):
                self.dragging = True
                self._offset = (event.pos[0] - self.rect.x, event.pos[1] - self.rect.y)
                return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False
        if event.type == pygame.MOUSEMOTION and self.dragging:
            self.rect.topleft = (event.pos[0] - self._offset[0], event.pos[1] - self._offset[1])
            self.rect.clamp_ip(pygame.display.get_surface().get_rect())
            return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        draw_window(surface, self.rect, self.title, self.title_color)


class TextInput:
    def __init__(self, max_length: int = 300) -> None:
        self.text = ""
        self.max_length = max_length
        self.focused = True
        self._blink_at = 0

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type != pygame.KEYDOWN:
            return False
        if event.key == pygame.K_BACKSPACE:
            self.text = self.text[:-1]
        elif event.key == pygame.K_v and event.mod & pygame.KMOD_CTRL:
            try:
                self.text = (self.text + pygame.scrap.get(pygame.SCRAP_TEXT).decode("utf-8")).strip()
            except Exception:
                pass
        elif event.unicode and event.unicode.isprintable() and len(self.text) < self.max_length:
            self.text += event.unicode
        return True

    def draw(self, surface: pygame.Surface, rect: pygame.Rect, now: int) -> None:
        pygame.draw.rect(surface, WHITE, rect)
        draw_bevel(surface, rect, raised=False)
        shown = self.text
        text = font(16).render(shown, False, BLACK)
        surface.blit(text, (rect.x + 6, rect.y + 7))
        if self.focused and (now // 500) % 2 == 0:
            caret_x = min(rect.right - 5, rect.x + 7 + text.get_width())
            pygame.draw.line(surface, BLACK, (caret_x, rect.y + 6), (caret_x, rect.bottom - 6))


class Button:
    def __init__(self, rect: pygame.Rect, label: str) -> None:
        self.rect = pygame.Rect(rect)
        self.label = label

    def draw(self, surface: pygame.Surface, active: bool = False) -> None:
        pygame.draw.rect(surface, FACE, self.rect)
        draw_bevel(surface, self.rect, not active)
        label = font(14).render(self.label, False, BLACK)
        surface.blit(label, label.get_rect(center=self.rect.center))

    def clicked(self, event: pygame.event.Event) -> bool:
        return (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                and self.rect.collidepoint(event.pos))
