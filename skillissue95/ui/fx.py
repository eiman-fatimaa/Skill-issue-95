from __future__ import annotations

import random

import pygame

from .theme import BLACK, FACE, NAVY, WHITE


class Effects:
    def __init__(self) -> None:
        self.shake = 0.0
        self.particles: list[list[float]] = []
        self.random = random.Random(95)

    def trigger_shake(self, amount: float = 6.0) -> None:
        self.shake = max(self.shake, amount)

    def burst(self, x: float, y: float, color=WHITE) -> None:
        for _ in range(10):
            self.particles.append([x, y, self.random.uniform(-70, 70),
                                  self.random.uniform(-100, 25), 0.7, color])

    def update(self, dt: float) -> None:
        self.shake = max(0.0, self.shake - dt * 18)
        for particle in self.particles:
            particle[0] += particle[2] * dt
            particle[1] += particle[3] * dt
            particle[3] += 150 * dt
            particle[4] -= dt
        self.particles[:] = [p for p in self.particles if p[4] > 0]

    def offset(self) -> tuple[int, int]:
        if self.shake <= 0:
            return 0, 0
        return (self.random.randint(-int(self.shake), int(self.shake)),
                self.random.randint(-int(self.shake), int(self.shake)))

    def draw(self, surface: pygame.Surface, scanlines: bool = False) -> None:
        for x, y, _, _, _, color in self.particles:
            pygame.draw.rect(surface, color, (int(x), int(y), 3, 3))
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
