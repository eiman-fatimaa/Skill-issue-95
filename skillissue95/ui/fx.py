from __future__ import annotations

import random
from dataclasses import dataclass

import pygame

from .theme import BLACK, FACE, NAVY, OLIVE, WHITE, font

FLOATING_TEXT_LIFETIME = 1.8


@dataclass
class FloatingText:
    x: float
    y: float
    text: str
    color: tuple[int, int, int]
    age: float = 0.0


class Effects:
    def __init__(self) -> None:
        self.shake = 0.0
        self.particles: list[list[float]] = []
        self.floating_texts: list[FloatingText] = []
        self.random = random.Random(95)

    def trigger_shake(self, amount: float = 6.0) -> None:
        self.shake = max(self.shake, amount)

    def burst(self, x: float, y: float, color=WHITE) -> None:
        for _ in range(10):
            self.particles.append([x, y, self.random.uniform(-70, 70),
                                  self.random.uniform(-100, 25), 0.7, color])

    def float_text(self, x: float, y: float, text: str, color=OLIVE) -> None:
        self.floating_texts.append(FloatingText(x, y, text, color))

    def update(self, dt: float) -> None:
        self.shake = max(0.0, self.shake - dt * 18)
        for particle in self.particles:
            particle[0] += particle[2] * dt
            particle[1] += particle[3] * dt
            particle[3] += 150 * dt
            particle[4] -= dt
        self.particles[:] = [p for p in self.particles if p[4] > 0]
        for floating_text in self.floating_texts:
            floating_text.y -= 48 * dt
            floating_text.age += dt
        self.floating_texts[:] = [
            item for item in self.floating_texts if item.age < FLOATING_TEXT_LIFETIME
        ]

    def offset(self) -> tuple[int, int]:
        if self.shake <= 0:
            return 0, 0
        return (self.random.randint(-int(self.shake), int(self.shake)),
                self.random.randint(-int(self.shake), int(self.shake)))

    def draw(self, surface: pygame.Surface, scanlines: bool = False) -> None:
        for x, y, _, _, _, color in self.particles:
            pygame.draw.rect(surface, color, (int(x), int(y), 3, 3))
        for item in self.floating_texts:
            alpha = max(0, int(255 * (1 - item.age / FLOATING_TEXT_LIFETIME)))
            label = font(20, bold=True).render(item.text, True, item.color)
            shadow = font(20, bold=True).render(item.text, True, BLACK)
            label.set_alpha(alpha)
            shadow.set_alpha(alpha)
            rect = label.get_rect(center=(round(item.x), round(item.y)))
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                surface.blit(shadow, (rect.x + dx, rect.y + dy))
            surface.blit(label, rect)
        if scanlines:
            for y in range(0, surface.get_height(), 4):
                pygame.draw.line(surface, (20, 45, 45), (0, y),
                                 (surface.get_width(), y), 1)

    @staticmethod
    def draw_bsod(surface: pygame.Surface, elapsed: float) -> None:
        surface.fill((0, 0, 128))
        text = pygame.font.SysFont("Courier New", 18, bold=True)
        lines = [
            "A fatal exception 0E has occurred at VIBE.SYS.",
            "The current application will be terminated.",
            "",
            "Press any key to restart the Folder Service.",
        ]
        for index, line in enumerate(lines):
            image = text.render(line, False, WHITE)
            surface.blit(image, (64, 105 + index * 36))
