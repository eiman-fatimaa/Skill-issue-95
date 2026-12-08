from __future__ import annotations

import math
from dataclasses import dataclass

from .personalities import get_personality


@dataclass
class IconBody:
    key: str
    name: str
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    radius: float = 24.0
    mass: float = 1.0
    fear: float = 1.0
    stamina: float = 1.0
    personality: str = "sarcastic"


class World:
    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = width, height
        self.bodies: list[IconBody] = []
        self.mood = 0.0
        self._accumulator = 0.0
        self._fixed_dt = 1 / 120
        self._last_cursor: tuple[float, float] | None = None
        self._cursor_velocity = (0.0, 0.0)
        self._cursor_still = 0.0

    def replace(
        self, files: list[tuple[str, str]], positions: dict[str, tuple[float, float]] | None = None,
        personalities: dict[str, str] | None = None,
    ) -> None:
        existing = {body.key: body for body in self.bodies}
        positions = positions or {}
        personalities = personalities or {}
        self.bodies = []
        for index, (key, name) in enumerate(files):
            if key in existing:
                body = existing[key]
                body.name = name
                body.personality = personalities.get(key, body.personality)
            else:
                x, y = positions.get(key, (96 + (index % 5) * 124, 145 + (index // 5) * 120))
                body = IconBody(key, name, x, y,
                                personality=personalities.get(key, "sarcastic"))
            self.bodies.append(body)

    def body_at(self, x: float, y: float, radius: float = 31) -> IconBody | None:
        return next((body for body in reversed(self.bodies)
                     if math.hypot(body.x - x, body.y - y) <= max(radius, body.radius)), None)

    def update(self, dt: float, cursor: tuple[float, float], frozen: bool = False) -> None:
        if frozen:
            return
        if self._last_cursor is not None:
            dx, dy = cursor[0] - self._last_cursor[0], cursor[1] - self._last_cursor[1]
            distance = math.hypot(dx, dy)
            self._cursor_still = self._cursor_still + dt if distance < 3 else 0.0
            scale = max(dt, 1 / 120)
            speed = math.hypot(dx / scale, dy / scale)
            if speed > 700:
                self._cursor_velocity = (dx / scale * 700 / speed, dy / scale * 700 / speed)
            else:
                self._cursor_velocity = (dx / scale, dy / scale)
        self._last_cursor = cursor
        self._accumulator += min(dt, 0.1)
        steps = 0
        while self._accumulator >= self._fixed_dt and steps < 12:
            self._step(cursor, self._fixed_dt)
            self._accumulator -= self._fixed_dt
            steps += 1

    def _step(self, cursor: tuple[float, float], dt: float) -> None:
        mood_scale = 1.0 + max(0.0, self.mood) * 1.8
        cell_size = 64
        grid: dict[tuple[int, int], list[IconBody]] = {}
        for body in self.bodies:
            grid.setdefault((int(body.x // cell_size), int(body.y // cell_size)), []).append(body)

        for body in self.bodies:
            personality = get_personality(body.personality)
            flee_radius, flee_force = 135.0, 360.0
            if personality.id == "weepy":
                flee_force, body.stamina = 230.0, min(1.0, body.stamina + dt * 0.09)
            elif personality.id == "savvy":
                flee_force = 450.0
            elif personality.id == "jolly":
                flee_force = 300.0
            elif personality.id == "sarcastic":
                flee_force = 185.0

            target_x, target_y = cursor
            if personality.id == "savvy":
                target_x += self._cursor_velocity[0] * 0.15
                target_y += self._cursor_velocity[1] * 0.15
            dx, dy = body.x - target_x, body.y - target_y
            distance = max(1.0, math.hypot(dx, dy))
            if distance < flee_radius * mood_scale and body.stamina > 0.02:
                strength = flee_force * mood_scale * (1 - distance / (flee_radius * mood_scale))
                if self._cursor_still > 0.8:
                    strength *= 0.3
                    body.stamina = min(1.0, body.stamina + dt * 0.5)
                body.vx += dx / distance * strength * dt
                body.vy += dy / distance * strength * dt
                body.stamina = max(0.0, body.stamina - dt * 0.14)
            else:
                body.stamina = min(1.0, body.stamina + dt * 0.12)
                if personality.id == "jolly" and distance > flee_radius * 1.4:
                    body.vx += (target_x - body.x) / distance * 18 * dt

            cell_x, cell_y = int(body.x // cell_size), int(body.y // cell_size)
            for gx in range(cell_x - 1, cell_x + 2):
                for gy in range(cell_y - 1, cell_y + 2):
                    for other in grid.get((gx, gy), []):
                        if other is body:
                            continue
                        ox, oy = body.x - other.x, body.y - other.y
                        separation = max(1.0, math.hypot(ox, oy))
                        if separation < body.radius + other.radius + 6:
                            body.vx += ox / separation * 70 * dt
                            body.vy += oy / separation * 70 * dt
            if self.mood > 0.55:
                neighbors = [
                    other for gx in range(cell_x - 2, cell_x + 3)
                    for gy in range(cell_y - 2, cell_y + 3)
                    for other in grid.get((gx, gy), [])
                    if other is not body and math.hypot(body.x - other.x, body.y - other.y) < 190
                ]
                if neighbors:
                    center_x = sum(item.x for item in neighbors) / len(neighbors)
                    center_y = sum(item.y for item in neighbors) / len(neighbors)
                    mean_vx = sum(item.vx for item in neighbors) / len(neighbors)
                    mean_vy = sum(item.vy for item in neighbors) / len(neighbors)
                    body.vx += ((center_x - body.x) * 0.025 + (mean_vx - body.vx) * 0.08) * dt
                    body.vy += ((center_y - body.y) * 0.025 + (mean_vy - body.vy) * 0.08) * dt

            body.vx *= 0.985
            body.vy *= 0.985
            speed = math.hypot(body.vx, body.vy)
            max_speed = 145 + self.mood * 100
            if speed > max_speed:
                body.vx *= max_speed / speed
                body.vy *= max_speed / speed
            body.x += body.vx * dt
            body.y += body.vy * dt
            if body.x < body.radius or body.x > self.width - body.radius:
                body.vx *= -0.7
                body.x = min(self.width - body.radius, max(body.radius, body.x))
            if body.y < body.radius + 35 or body.y > self.height - body.radius - 42:
                body.vy *= -0.7
                body.y = min(self.height - body.radius - 42, max(body.radius + 35, body.y))

