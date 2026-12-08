from __future__ import annotations

import math
from dataclasses import dataclass

from .config import DIFFICULTY, DIFFICULTY_DEFAULT
from .personalities import get_personality


@dataclass
class IconBody:
    key: str
    name: str
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    radius: float = DIFFICULTY[DIFFICULTY_DEFAULT]["icon_radius"]
    mass: float = 1.0
    fear: float = 1.0
    stamina: float = 1.0
    personality: str = "sarcastic"
    home_x: float | None = None
    home_y: float | None = None


class World:
    def __init__(self, width: int, height: int, difficulty: str = DIFFICULTY_DEFAULT) -> None:
        if difficulty not in DIFFICULTY:
            raise ValueError(f"Unknown difficulty: {difficulty}")
        self.width, self.height = width, height
        self.difficulty = difficulty
        self.params = DIFFICULTY[difficulty]
        self.bodies: list[IconBody] = []
        self.mood = 0.0
        self._accumulator = 0.0
        self._fixed_dt = 1 / self.params["simulation_hz"]
        self._last_cursor: tuple[float, float] | None = None
        self._cursor_velocity = (0.0, 0.0)
        self._cursor_still = 0.0
        self._elapsed = 0.0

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
                if body.home_x is None or body.home_y is None:
                    body.home_x, body.home_y = body.x, body.y
            else:
                x, y = positions.get(key, (96 + (index % 5) * 124, 145 + (index // 5) * 120))
                body = IconBody(key, name, x, y,
                                personality=personalities.get(key, "sarcastic"),
                                home_x=x, home_y=y)
            self.bodies.append(body)

    def body_at(self, x: float, y: float, radius: float | None = None) -> IconBody | None:
        radius = self.params["icon_hitbox_default_radius"] if radius is None else radius
        return next((body for body in reversed(self.bodies)
                     if abs(body.x - x) <= max(radius, body.radius + self.params["icon_hitbox_extra"])
                     and body.y - body.radius - self.params["icon_hitbox_top_extra"] <= y <= body.y + body.radius
                     + self.params["icon_hitbox_bottom_extra"]), None)

    def update(self, dt: float, cursor: tuple[float, float], frozen: bool = False) -> None:
        if frozen:
            return
        self._elapsed += min(dt, 0.1)
        if self._last_cursor is not None:
            dx, dy = cursor[0] - self._last_cursor[0], cursor[1] - self._last_cursor[1]
            distance = math.hypot(dx, dy)
            self._cursor_still = (self._cursor_still + dt
                                  if distance < self.params["cursor_still_distance"] else 0.0)
            scale = max(dt, self._fixed_dt)
            speed = math.hypot(dx / scale, dy / scale)
            speed_limit = self.params["cursor_speed_limit"]
            if speed > speed_limit:
                self._cursor_velocity = (dx / scale * speed_limit / speed,
                                         dy / scale * speed_limit / speed)
            else:
                self._cursor_velocity = (dx / scale, dy / scale)
        self._last_cursor = cursor
        self._accumulator += min(dt, self.params["frame_delta_cap"])
        steps = 0
        while self._accumulator >= self._fixed_dt and steps < self.params["max_substeps"]:
            self._step(cursor, self._fixed_dt)
            self._accumulator -= self._fixed_dt
            steps += 1

    def _step(self, cursor: tuple[float, float], dt: float) -> None:
        p = self.params
        mood_scale = 1.0 + max(0.0, self.mood) * p["mood_scale"]
        chase_pace = max(0.28, 1.0 - self._elapsed / 75.0 * 0.72)
        cell_size = p["spatial_cell_size"]
        grid: dict[tuple[int, int], list[IconBody]] = {}
        for body in self.bodies:
            grid.setdefault((int(body.x // cell_size), int(body.y // cell_size)), []).append(body)

        for body in self.bodies:
            personality = get_personality(body.personality)
            flee_radius = p["flee_radius"]
            personality_multiplier = p["personality_force"].get(personality.id, 1.0)
            personality_multiplier *= {
                "showoff": 1.7, "hoarder": 0.9, "napper": 0.35,
                "copycat": 1.2, "drama_queen": 1.5, "know_it_all": 1.35,
            }.get(personality.id, 1.0)
            flee_force = p["repulsion_strength"] * personality_multiplier
            if personality.id == "napper":
                flee_radius = 135.0
            flee_force *= chase_pace
            dash = (0.55 + 1.15 * abs(math.sin(self._elapsed * 6.0 + body.x * 0.01))
                    if personality.id == "drama_queen" else 1.0)
            if personality.id == "drama_queen":
                flee_force *= dash
            prediction = (0.32 if personality.id == "know_it_all"
                          else p["prediction_seconds"])
            target_x = cursor[0] + self._cursor_velocity[0] * prediction
            target_y = cursor[1] + self._cursor_velocity[1] * prediction
            dx, dy = body.x - target_x, body.y - target_y
            distance = max(1.0, math.hypot(dx, dy))
            if distance < flee_radius * mood_scale and body.stamina > p["stamina_floor"]:
                strength = flee_force * mood_scale * (1 - distance / (flee_radius * mood_scale))
                strength *= body.stamina
                if self._cursor_still > p["cursor_still_duration"]:
                    strength *= p["still_force_multiplier"]
                    body.stamina = min(1.0, body.stamina + dt * p["still_stamina_recovery"])
                body.vx += dx / distance * strength * dt
                body.vy += dy / distance * strength * dt
                if personality.id == "know_it_all":
                    cursor_speed = math.hypot(*self._cursor_velocity)
                    if cursor_speed > 30:
                        side_x = -self._cursor_velocity[1] / cursor_speed
                        side_y = self._cursor_velocity[0] / cursor_speed
                        body.vx += side_x * strength * 0.7 * dt
                        body.vy += side_y * strength * 0.7 * dt
                body.stamina = max(0.0, body.stamina - dt * p["stamina_drain"]
                                   * p["personality_drain"].get(personality.id, 1.0))
            else:
                body.stamina = min(1.0, body.stamina + dt * p["stamina_recovery"]
                                   * p["personality_recovery"].get(personality.id, 1.0))
                seek_strength = p["personality_seek"].get(personality.id, 0.0)
                if seek_strength and distance > flee_radius * 1.4:
                    body.vx += (target_x - body.x) / distance * seek_strength * dt

            edge = p["edge_avoidance_distance"]
            left = p["icon_edge_x_extent"]
            right = self.width - p["icon_edge_x_extent"]
            top, bottom = body.radius + p["top_margin"], self.height - body.radius - p["bottom_margin"]
            if body.x - left < edge:
                body.vx += p["edge_avoidance_force"] * (edge - (body.x - left)) / edge * dt
            if right - body.x < edge:
                body.vx -= p["edge_avoidance_force"] * (edge - (right - body.x)) / edge * dt
            if body.y - top < edge:
                body.vy += p["edge_avoidance_force"] * (edge - (body.y - top)) / edge * dt
            if bottom - body.y < edge:
                body.vy -= p["edge_avoidance_force"] * (edge - (bottom - body.y)) / edge * dt

            if personality.id == "hoarder":
                home_x = body.x if body.home_x is None else body.home_x
                home_y = body.y if body.home_y is None else body.home_y
                body.vx += (home_x - body.x) * 0.08 * dt
                body.vy += (home_y - body.y) * 0.08 * dt
                if distance < flee_radius and len(self.bodies) > 1:
                    neighbor = min((item for item in self.bodies if item is not body),
                                   key=lambda item: (item.x - body.x) ** 2
                                   + (item.y - body.y) ** 2)
                    toward_x, toward_y = neighbor.x - body.x, neighbor.y - body.y
                    neighbor_distance = max(1.0, math.hypot(toward_x, toward_y))
                    body.vx += toward_x / neighbor_distance * 180.0 * dt
                    body.vy += toward_y / neighbor_distance * 180.0 * dt
            elif personality.id == "copycat" and len(self.bodies) > 1:
                other = min((item for item in self.bodies if item is not body),
                            key=lambda item: (item.x - body.x) ** 2 + (item.y - body.y) ** 2)
                body.vx += (other.vx - body.vx) * 1.4 * dt
                body.vy += (other.vy - body.vy) * 1.4 * dt

            cell_x, cell_y = int(body.x // cell_size), int(body.y // cell_size)
            for gx in range(cell_x - 1, cell_x + 2):
                for gy in range(cell_y - 1, cell_y + 2):
                    for other in grid.get((gx, gy), []):
                        if other is body:
                            continue
                        ox, oy = body.x - other.x, body.y - other.y
                        separation = max(1.0, math.hypot(ox, oy))
                        if separation < body.radius + other.radius + p["separation_padding"]:
                            body.vx += ox / separation * p["separation_force"] * dt
                            body.vy += oy / separation * p["separation_force"] * dt
            if self.mood > p["mood_flock_threshold"]:
                neighbors = [
                    other for gx in range(cell_x - 2, cell_x + 3)
                    for gy in range(cell_y - 2, cell_y + 3)
                    for other in grid.get((gx, gy), [])
                    if other is not body and math.hypot(body.x - other.x, body.y - other.y) < p["flock_radius"]
                ]
                if neighbors:
                    center_x = sum(item.x for item in neighbors) / len(neighbors)
                    center_y = sum(item.y for item in neighbors) / len(neighbors)
                    mean_vx = sum(item.vx for item in neighbors) / len(neighbors)
                    mean_vy = sum(item.vy for item in neighbors) / len(neighbors)
                    body.vx += ((center_x - body.x) * p["flock_center_force"]
                                + (mean_vx - body.vx) * p["flock_velocity_force"]) * dt
                    body.vy += ((center_y - body.y) * p["flock_center_force"]
                                + (mean_vy - body.vy) * p["flock_velocity_force"]) * dt

            body.vx *= p["damping"]
            body.vy *= p["damping"]
            speed = math.hypot(body.vx, body.vy)
            personality_speed = {
                "showoff": 1250.0, "hoarder": 900.0, "napper": 900.0,
                "copycat": 900.0, "drama_queen": 1100.0, "know_it_all": 1000.0,
            }.get(personality.id, p["max_speed"])
            if personality.id == "drama_queen":
                personality_speed *= dash
            max_speed = min(p["max_speed"], personality_speed) * chase_pace
            if speed > max_speed:
                body.vx *= max_speed / speed
                body.vy *= max_speed / speed
            body.x += body.vx * dt
            body.y += body.vy * dt
            if body.x < p["icon_edge_x_extent"] or body.x > self.width - p["icon_edge_x_extent"]:
                body.vx *= -p["bounce_damping"]
                body.x = min(self.width - p["icon_edge_x_extent"],
                             max(p["icon_edge_x_extent"], body.x))
            if body.y < body.radius + p["top_margin"] or body.y > self.height - body.radius - p["bottom_margin"]:
                body.vy *= -p["bounce_damping"]
                body.y = min(self.height - body.radius - p["bottom_margin"],
                             max(body.radius + p["top_margin"], body.y))

