from __future__ import annotations

from datetime import datetime
from pathlib import Path
import random
from typing import Any

import pygame

from ..physics import World
from ..sandbox import FileSandbox
from .theme import (
    BLACK, BLUE, DARK, FACE, HIGHLIGHT, MAROON, NAVY, OLIVE, SHADOW, TEAL, WHITE,
    draw_bevel, draw_window, font,
)
from .widgets import TextInput, Window


class Desktop:
    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = width, height
        self.log_window = Window(pygame.Rect(width - 342, 72, 326, 295), "System Event Log")
        self.vibe_window = Window(pygame.Rect(width - 342, 380, 326, 226), "Vibe Meter")
        self.logs: list[tuple[str, str]] = []
        self.lock_dither = pygame.Surface((width, height), pygame.SRCALPHA)
        for y in range(0, height - 38, 8):
            for x in range(0, width, 8):
                if (x // 8 + y // 8) % 2 == 0:
                    pygame.draw.rect(self.lock_dither, (0, 0, 0, 70), (x, y, 8, 8))
        self.log("10:00:00  FolderSvc  desktop initialized")

    def log(self, text: str, kind: str = "info") -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.logs.append((stamp, text))
        self.logs[:] = self.logs[-80:]

    def handle_window_event(self, event: pygame.event.Event) -> bool:
        return self.log_window.handle_event(event) or self.vibe_window.handle_event(event)

    @staticmethod
    def _icon(surface: pygame.Surface, name: str, x: int, y: int, selected: bool) -> None:
        if selected:
            pygame.draw.rect(surface, (0, 0, 128, 100), (x - 37, y - 15, 74, 83))
        extension = Path(name).suffix.lower()
        color = {
            ".txt": (255, 255, 255), ".md": (255, 255, 255), ".pdf": (210, 80, 80),
            ".zip": (180, 160, 80), ".png": (80, 160, 110), ".xlsx": (50, 130, 70),
        }.get(extension, (210, 210, 210))
        pygame.draw.rect(surface, BLACK, (x - 13, y - 15, 27, 31))
        pygame.draw.rect(surface, color, (x - 12, y - 16, 25, 30))
        pygame.draw.polygon(surface, (220, 220, 220),
                            [(x + 5, y - 16), (x + 13, y - 8), (x + 5, y - 8)])
        for offset in (0, 1, 2):
            pygame.draw.line(surface, (90, 90, 90), (x - 7, y - 3 + offset * 5),
                             (x + 7, y - 3 + offset * 5), 1)
        label = font(12).render(name[:18], False, WHITE)
        surface.blit(label, label.get_rect(center=(x, y + 28)))

    def draw(
        self, surface: pygame.Surface, world: World, memory, sandbox: FileSandbox,
        vision, state: str, selected: str | None, smile_status: str, smile_score: float,
        excuse_input: TextInput, reply: str, camera_message: str, now: int,
        locked: bool, camera_state: str = "MISSING", debug_enabled: bool = False,
    ) -> None:
        surface.fill(TEAL)
        for body in world.bodies:
            self._icon(surface, body.name, int(body.x), int(body.y),
                       selected == body.name)
            bar_x, bar_y = int(body.x) - 13, int(body.y) + 47
            pygame.draw.rect(surface, DARK, (bar_x, bar_y, 27, 4))
            pygame.draw.rect(surface, OLIVE, (bar_x, bar_y, int(27 * body.stamina), 4))

        self.log_window.draw(surface)
        log_area = pygame.Rect(self.log_window.rect.x + 10, self.log_window.rect.y + 32,
                               self.log_window.rect.width - 20, self.log_window.rect.height - 44)
        pygame.draw.rect(surface, WHITE, log_area)
        draw_bevel(surface, log_area, raised=False)
        visible = self.logs[-12:]
        for index, (stamp, text) in enumerate(visible):
            prefix = "> " if "excuse" in text.lower() else "! " if "action" in text.lower() else "  "
            line = font(11, mono=True).render(f"{stamp} {prefix}{text}"[:43], False, BLACK)
            surface.blit(line, (log_area.x + 5, log_area.y + 4 + index * 18))

        self.vibe_window.draw(surface)
        status_color = OLIVE if smile_status == "GENUINE" else MAROON if smile_status == "FAKE" else DARK
        pygame.draw.rect(surface, WHITE, (self.vibe_window.rect.x + 10,
                                          self.vibe_window.rect.y + 34, 128, 90))
        if vision and vision.latest_frame is not None:
            try:
                frame = vision.latest_frame
                rgb = frame[:, :, ::-1].transpose(1, 0, 2).copy()
                preview = pygame.surfarray.make_surface(rgb)
                preview = pygame.transform.scale(preview, (124, 86))
                surface.blit(preview, (self.vibe_window.rect.x + 12,
                                       self.vibe_window.rect.y + 36))
            except (ValueError, pygame.error):
                pass
        else:
            no_cam = font(11).render("CAMERA OFFLINE", False, BLACK)
            surface.blit(no_cam, (self.vibe_window.rect.x + 23, self.vibe_window.rect.y + 71))
        pygame.draw.rect(surface, DARK, (self.vibe_window.rect.x + 153,
                                        self.vibe_window.rect.y + 48, 145, 15))
        pygame.draw.rect(surface, status_color, (self.vibe_window.rect.x + 154,
                                                self.vibe_window.rect.y + 49,
                                                int(143 * max(0.0, min(1.0, smile_score))), 13))
        labels = [
            f"Vibe: {smile_status}",
            f"Vibe: {smile_score:.2f}",
            f"Mood: {memory.mood.value:+.2f}",
            f"Camera: {camera_state}",
        ]
        if debug_enabled:
            labels.append("F1: debug lock toggle")
        for index, label in enumerate(labels):
            image = font(12).render(label, False, BLACK)
            surface.blit(image, (self.vibe_window.rect.x + 153,
                                 self.vibe_window.rect.y + 73 + index * 20))
        cam = font(10).render(camera_message[:48], False, BLACK)
        surface.blit(cam, (self.vibe_window.rect.x + 12, self.vibe_window.rect.bottom - 21))

        self._draw_taskbar(surface, smile_status, camera_state)
        if state in {"interrogate", "thinking", "verdict", "open"}:
            self._draw_dialog(surface, state, selected, excuse_input, reply, now)
        if locked:
            if not hasattr(self, "_lock_started"):
                self._lock_started = __import__("time").monotonic()
                self._failure_text = None
            self._draw_lock(surface, camera_state, camera_message)
        else:
            self._lock_started = None
            self._failure_text = None

    def _draw_taskbar(self, surface: pygame.Surface, smile_status: str, camera_state: str) -> None:
        rect = pygame.Rect(0, self.height - 38, self.width, 38)
        pygame.draw.rect(surface, FACE, rect)
        draw_bevel(surface, rect)
        start = pygame.Rect(5, self.height - 33, 72, 28)
        pygame.draw.rect(surface, FACE, start)
        draw_bevel(surface, start)
        logo = font(14, bold=True).render("Start", False, BLACK)
        surface.blit(logo, (start.x + 24, start.y + 6))
        title = font(13).render("Skill Issue 95", False, BLACK)
        surface.blit(title, (96, self.height - 27))
        camera_color = OLIVE if camera_state == "CONNECTED" else MAROON if camera_state == "LOST" else DARK
        pygame.draw.rect(surface, camera_color, (self.width - 128, self.height - 25, 9, 9))
        state_label = font(9).render(camera_state, False, BLACK)
        surface.blit(state_label, (self.width - 115, self.height - 26))
        clock = datetime.now().strftime("%I:%M %p")
        time_text = font(12).render(clock, False, BLACK)
        surface.blit(time_text, (self.width - 96, self.height - 27))

    def _draw_dialog(self, surface, state, selected, excuse_input, reply, now) -> None:
        rect = pygame.Rect((self.width - 490) // 2, (self.height - 220) // 2, 490, 220)
        draw_window(surface, rect, {
            "interrogate": "Folder Service: permission required",
            "thinking": "Folder Service: checking vibes...",
            "verdict": "Message from your file",
            "open": f"Notepad - {selected or 'File'}",
        }[state])
        content = pygame.Rect(rect.x + 16, rect.y + 40, rect.width - 32, rect.height - 57)
        pygame.draw.rect(surface, WHITE, content)
        draw_bevel(surface, content, raised=False)
        if state == "interrogate":
            lines = ["This file is not convinced you need it.", "Explain yourself (300 chars max):"]
            for index, text in enumerate(lines):
                surface.blit(font(15).render(text, False, BLACK), (content.x + 12, content.y + 13 + index * 25))
            excuse_input.draw(surface, pygame.Rect(content.x + 12, content.y + 74,
                                                    content.width - 24, 32), now)
            surface.blit(font(12).render("ENTER: submit    ESC: cancel", False, BLACK),
                         (content.x + 12, content.bottom - 25))
        elif state == "thinking":
            surface.blit(font(16).render("Consulting the Folder Service...", False, BLACK),
                         (content.x + 18, content.y + 24))
            surface.blit(font(13).render("The file is judging your punctuation.", False, BLACK),
                         (content.x + 18, content.y + 55))
        elif state == "verdict":
            self._draw_wrapped(surface, reply, content.x + 12, content.y + 14, content.width - 24)
            surface.blit(font(12).render("ENTER / ESC to continue", False, BLACK),
                         (content.x + 12, content.bottom - 25))
        else:
            self._draw_wrapped(surface, reply, content.x + 12, content.y + 12, content.width - 24)
            surface.blit(font(12).render("ESC to close", False, BLACK),
                         (content.x + 12, content.bottom - 25))

    @staticmethod
    def _draw_wrapped(surface, text, x, y, width) -> None:
        current = ""
        line_height = 20
        for word in str(text).split():
            candidate = f"{current} {word}".strip()
            if font(15).size(candidate)[0] > width and current:
                surface.blit(font(15).render(current, False, BLACK), (x, y))
                y += line_height
                current = word
            else:
                current = candidate
        if current:
            surface.blit(font(15).render(current, False, BLACK), (x, y))

    def _draw_lock(self, surface, camera_state: str, camera_message: str) -> None:
        surface.blit(self.lock_dither, (0, 0))
        rect = pygame.Rect((self.width - 370) // 2, (self.height - 170) // 2, 370, 170)
        draw_window(surface, rect, "Vibe Check")
        elapsed = __import__("time").monotonic() - self._lock_started
        evaluating = elapsed < 1.2
        if evaluating:
            label_text = "Checking vibes..."
        else:
            if self._failure_text is None:
                self._failure_text = random.choice((
                    "Vibe check failed.", "Your vibes were reviewed and found lacking.",
                    "Vibes insufficient. Please try having some.",
                    "This incident has been logged. Nobody will read it.",
                ))
            if camera_message.startswith("Vibe detector error:"):
                label_text = camera_message[:40]
            else:
                label_text = ("No camera. No vibes. No access." if camera_state != "CONNECTED"
                              else self._failure_text)
        label = font(16).render(label_text, False, BLACK)
        surface.blit(label, label.get_rect(center=(rect.centerx, rect.y + 65)))
        if not evaluating:
            pygame.draw.circle(surface, MAROON, (rect.x + 34, rect.y + 64), 10)
            pygame.draw.line(surface, WHITE, (rect.x + 30, rect.y + 60), (rect.x + 38, rect.y + 68), 2)
            pygame.draw.line(surface, WHITE, (rect.x + 38, rect.y + 60), (rect.x + 30, rect.y + 68), 2)
        bar = pygame.Rect(rect.x + 28, rect.y + 94, rect.width - 56, 16)
        pygame.draw.rect(surface, WHITE, bar)
        draw_bevel(surface, bar, raised=False)
        amount = min(1.0, elapsed / 1.2)
        pygame.draw.rect(surface, NAVY, (bar.x + 2, bar.y + 2, int((bar.width - 4) * amount), bar.height - 4))
        button = pygame.Rect(rect.centerx - 32, rect.y + 119, 64, 26)
        pygame.draw.rect(surface, FACE, button); draw_bevel(surface, button)
        surface.blit(font(13).render("OK", False, BLACK), (button.x + 22, button.y + 5))
