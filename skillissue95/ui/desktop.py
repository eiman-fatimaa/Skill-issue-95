from __future__ import annotations

from datetime import datetime
from pathlib import Path
import time
import pygame

from ..config import (
    MAX_CHECK_SECONDS, MIN_CHECK_SECONDS, RETRY_CHECK_SECONDS, SMILE_HOLD_SECONDS,
)
from ..physics import World
from ..sandbox import FileSandbox
from .theme import (
    BLACK, DARK, FACE, MAROON, NAVY, OLIVE, TEAL, WHITE,
    draw_bevel, draw_window, font,
)
from .widgets import TextInput, Window


class Desktop:
    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = width, height
        self.vibe_window = Window(pygame.Rect(width - 342, 72, 326, 226), "Vibe Meter")
        self.logs: list[tuple[str, str]] = []
        self.wallpaper_source: pygame.Surface | None = None
        self.background_mode = "Stretch"
        self.wallpaper_cache: pygame.Surface | None = None
        self.context_menu_pos: tuple[int, int] | None = None
        self.context_menu_level = "root"
        self.vibe_dialog_state = "checking"
        self.bypass_requested = False
        self.check_started = time.monotonic()
        self.failure_started: float | None = None
        self.failure_text: str | None = None
        self.acceptance_details = ""
        self.lock_dither = pygame.Surface((width, height), pygame.SRCALPHA)
        for y in range(0, height - 38, 8):
            for x in range(0, width, 8):
                if (x // 8 + y // 8) % 2 == 0:
                    pygame.draw.rect(self.lock_dither, (0, 0, 0, 70), (x, y, 8, 8))
        self.log("10:00:00  FolderSvc  desktop initialized")
        self._load_wallpaper()

    def start_checking(self, now: float | None = None) -> None:
        self.vibe_dialog_state = "checking"
        self.check_started = time.monotonic() if now is None else now
        self.failure_started = None
        self.failure_text = None

    def update_vibe_dialog(self, now: float, unlocked: bool) -> None:
        if self.vibe_dialog_state == "unlocked":
            if not unlocked:
                self.start_checking(now)
            return
        elapsed = now - self.check_started
        if (self.vibe_dialog_state == "checking" and unlocked
                and elapsed >= MIN_CHECK_SECONDS):
            self.vibe_dialog_state = "unlocked"
            self.failure_started = None
            self.failure_text = None
            return
        if (self.vibe_dialog_state == "checking"
                and elapsed >= MAX_CHECK_SECONDS):
            self.vibe_dialog_state = "failed"
            self.failure_started = now
            self.failure_text = "Vibe check failed."
        elif self.vibe_dialog_state == "failed":
            if unlocked:
                self.vibe_dialog_state = "unlocked"
                self.failure_started = None
                self.failure_text = None
            elif (self.failure_started is not None
                  and now - self.failure_started >= RETRY_CHECK_SECONDS):
                self.start_checking(now)

    def handle_vibe_dialog_event(self, event: pygame.event.Event,
                                 now: float | None = None) -> bool:
        if (self.vibe_dialog_state == "failed" and event.type == pygame.MOUSEBUTTONDOWN
                and event.button == 1 and self._vibe_dialog_ok_rect().collidepoint(event.pos)):
            self.bypass_requested = True
            self.start_checking(now)
            return True
        return False

    def _vibe_dialog_ok_rect(self) -> pygame.Rect:
        return self.lock_continue_rect()

    def _load_wallpaper(self) -> None:
        asset_dirs = (Path(__file__).resolve().parents[1] / "assets",
                      Path.cwd() / "assets")
        candidates = [directory / filename for filename in ("wallpaper.png", "wallpaper.jpg")
                      for directory in asset_dirs]
        for path in candidates:
            if not path.is_file():
                continue
            try:
                self.wallpaper_source = pygame.image.load(str(path)).convert()
                break
            except (pygame.error, OSError):
                continue
        if self.wallpaper_source is None:
            self.log("Wallpaper unavailable; using teal desktop.", "warning")
        self.set_background_mode("Stretch")

    def set_background_mode(self, mode: str) -> None:
        if mode not in {"Center", "Tile", "Stretch"}:
            raise ValueError(f"Unknown desktop background mode: {mode}")
        self.background_mode = mode
        size = (self.width, self.height - 38)
        cached = pygame.Surface(size).convert()
        cached.fill(TEAL)
        image = self.wallpaper_source
        if image is not None:
            if mode == "Stretch":
                image = pygame.transform.smoothscale(image, size)
                cached.blit(image, (0, 0))
            elif mode == "Center":
                cached.blit(image, ((size[0] - image.get_width()) // 2,
                                    (size[1] - image.get_height()) // 2))
            else:
                for y in range(0, size[1], image.get_height()):
                    for x in range(0, size[0], image.get_width()):
                        cached.blit(image, (x, y))
        self.wallpaper_cache = cached

    def _blit_wallpaper(self, surface: pygame.Surface) -> None:
        if self.wallpaper_cache is None:
            return
        surface.blit(self.wallpaper_cache, (0, 0))

    def handle_menu_event(self, event: pygame.event.Event, world: World,
                          state: str, locked: bool = False) -> bool:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE and self.context_menu_pos:
            self.context_menu_pos = None
            return True
        if event.type != pygame.MOUSEBUTTONDOWN:
            return False
        if event.button == 3 and state == "desktop" and not locked:
            pos = event.pos
            if self.vibe_window.rect.collidepoint(pos) or world.body_at(*pos):
                return False
            x = min(pos[0], self.width - 160 - 172 - 164)
            y = min(pos[1], self.height - 38 - 84)
            self.context_menu_pos = (max(0, x), max(0, y))
            self.context_menu_level = "root"
            return True
        if event.button != 1 or self.context_menu_pos is None:
            return False
        x, y = self.context_menu_pos
        if pygame.Rect(x, y, 160, 28).collidepoint(event.pos):
            self.context_menu_level = "properties"
            return True
        if self.context_menu_level in {"properties", "background"} and pygame.Rect(
                x + 160, y, 172, 28).collidepoint(event.pos):
            self.context_menu_level = "background"
            return True
        if self.context_menu_level == "background":
            modes = ("Center", "Tile", "Stretch")
            menu = pygame.Rect(x + 332, y, 164, 28 * len(modes))
            if menu.collidepoint(event.pos):
                mode = modes[(event.pos[1] - y) // 28]
                self.set_background_mode(mode)
                self.log(f"Desktop background: {mode}.")
                self.context_menu_pos = None
                return True
        self.context_menu_pos = None
        return False

    def _draw_context_menu(self, surface: pygame.Surface) -> None:
        if self.context_menu_pos is None:
            return
        x, y = self.context_menu_pos
        self._menu_item(surface, pygame.Rect(x, y, 160, 28), "Properties", True)
        if self.context_menu_level in {"properties", "background"}:
            self._menu_item(surface, pygame.Rect(x + 160, y, 172, 28), "Background", True)
        if self.context_menu_level == "background":
            for index, mode in enumerate(("Center", "Tile", "Stretch")):
                self._menu_item(surface, pygame.Rect(x + 332, y + index * 28, 164, 28),
                                mode, mode == self.background_mode)

    @staticmethod
    def _menu_item(surface: pygame.Surface, rect: pygame.Rect, label: str,
                   submenu: bool = False) -> None:
        pygame.draw.rect(surface, FACE, rect)
        draw_bevel(surface, rect)
        surface.blit(font(14).render(label, False, BLACK), (rect.x + 10, rect.y + 6))
        if submenu:
            surface.blit(font(14).render(">", False, BLACK), (rect.right - 20, rect.y + 6))

    def log(self, text: str, kind: str = "info") -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.logs.append((stamp, text))
        self.logs[:] = self.logs[-80:]

    def handle_window_event(self, event: pygame.event.Event) -> bool:
        return self.vibe_window.handle_event(event)

    def dialog_rect(self, state: str) -> pygame.Rect:
        dialog_height = (
            470 if state in {"interrogate", "thinking"}
            else 420 if state == "open"
            else 240 if state == "error"
            else 220
        )
        return pygame.Rect(
            (self.width - 490) // 2, (self.height - dialog_height) // 2, 490, dialog_height,
        )

    def dialog_close_rect(self, state: str) -> pygame.Rect:
        rect = self.dialog_rect(state)
        return pygame.Rect(rect.right - 25, rect.y + 6, 14, 14)

    def handle_dialog_close_event(self, event: pygame.event.Event, state: str) -> bool:
        if (state not in {"interrogate", "thinking", "error", "accepted", "open"}
                or event.type != pygame.MOUSEBUTTONDOWN or event.button != 1):
            return False
        rect = self.dialog_rect(state)
        ok_rect = pygame.Rect(rect.right - 108, rect.bottom - 42, 84, 26)
        return self.dialog_close_rect(state).collidepoint(event.pos) or (
            state in {"error", "accepted"} and ok_rect.collidepoint(event.pos)
        )

    def lock_continue_rect(self) -> pygame.Rect:
        rect = pygame.Rect((self.width - 370) // 2, (self.height - 170) // 2, 370, 170)
        return pygame.Rect(rect.centerx - 60, rect.y + 119, 120, 30)

    @staticmethod
    def _wrapped_label(name: str, face: pygame.font.Font, width: int = 136) -> list[str]:
        lines: list[str] = []
        remaining = name
        for _ in range(2):
            if not remaining:
                break
            end = len(remaining)
            while end > 1 and face.size(remaining[:end])[0] > width:
                end -= 1
            if end < len(remaining):
                split = remaining.rfind("_", 0, end + 1)
                if split > 1:
                    end = split + 1
            lines.append(remaining[:end].rstrip())
            remaining = remaining[end:].lstrip()
        if remaining and lines:
            last = lines[-1]
            while last and face.size(last + "…")[0] > width:
                last = last[:-1]
            lines[-1] = last + "…"
        return lines

    @staticmethod
    def _icon(surface: pygame.Surface, name: str, x: int, y: int, selected: bool,
              hovered: bool = False) -> None:
        hit_rect = pygame.Rect(x - 74, y - 42, 148, 134)
        extension = Path(name).suffix.lower()
        badge_colors = {
            ".txt": (0, 0, 128), ".md": (128, 0, 128), ".py": (0, 96, 160),
            ".pdf": (180, 0, 0), ".zip": (128, 96, 0), ".png": (0, 128, 0),
            ".xlsx": (0, 100, 0), ".csv": (0, 128, 128), ".docx": (16, 132, 208),
        }
        page = pygame.Rect(x - 34, y - 40, 68, 80)
        if hovered:
            pygame.draw.rect(surface, NAVY, hit_rect)
        elif selected:
            pygame.draw.rect(surface, NAVY, pygame.Rect(x - 38, y - 42, 76, 82))
        pygame.draw.rect(surface, WHITE, page)
        pygame.draw.rect(surface, BLACK, page, 2)
        fold = 13
        pygame.draw.polygon(surface, FACE,
                            [(page.right - fold, page.top + 1), (page.right - 1, page.top + fold),
                             (page.right - fold, page.top + fold)])
        pygame.draw.line(surface, BLACK, (page.right - fold, page.top + 1),
                         (page.right - fold, page.top + fold), 2)
        pygame.draw.line(surface, BLACK, (page.right - fold, page.top + fold),
                         (page.right - 1, page.top + fold), 2)
        pygame.draw.line(surface, BLACK, (page.right - fold, page.top + 1),
                         (page.right - 1, page.top + fold), 2)
        for offset in (0, 1, 2):
            yline = page.top + 28 + offset * 8
            pygame.draw.line(surface, (128, 128, 128), (page.left + 9, yline),
                             (page.right - 9, yline), 1)
        badge = pygame.Rect(x - 23, y + 12, 46, 16)
        pygame.draw.rect(surface, badge_colors.get(extension, (96, 96, 96)), badge)
        pygame.draw.rect(surface, BLACK, badge, 1)
        ext_label = extension[1:5].upper() if extension else "FILE"
        ext_text = font(10, bold=True).render(ext_label, False, WHITE)
        surface.blit(ext_text, ext_text.get_rect(center=badge.center))

        label_font = font(16)
        lines = Desktop._wrapped_label(name, label_font)
        label_top = y + 51
        for index, line in enumerate(lines):
            image = label_font.render(line, False, WHITE)
            rect = image.get_rect(center=(x, label_top + index * 19))
            shadow = label_font.render(line, False, BLACK)
            surface.blit(shadow, (rect.x + 1, rect.y + 1))
            surface.blit(image, rect)

    def draw(
        self, surface: pygame.Surface, world: World, memory, sandbox: FileSandbox,
        vision, state: str, selected: str | None, smile_status: str, smile_score: float,
        excuse_input: TextInput, reply: str, camera_message: str, now: int,
        locked: bool, camera_state: str = "MISSING", debug_enabled: bool = False,
        error_message: str = "",
        chat_messages: list[tuple[str, str]] | None = None,
        chat_scroll: int = 0,
        round_label: str = "",
        chat_access_granted: bool = True,
    ) -> None:
        surface.fill(TEAL)
        self._blit_wallpaper(surface)
        for body in world.bodies:
            hovered = pygame.Rect(int(body.x) - 74, int(body.y) - 42, 148, 134).collidepoint(
                pygame.mouse.get_pos())
            self._icon(surface, body.name, int(body.x), int(body.y),
                       selected == body.name, hovered)
            bar_x, bar_y = int(body.x) - 13, int(body.y) + 84
            pygame.draw.rect(surface, DARK, (bar_x, bar_y, 27, 4))
            pygame.draw.rect(surface, OLIVE, (bar_x, bar_y, int(27 * body.stamina), 4))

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
            f"VIBE   {smile_status}",
            f"SMILE  {smile_score:.2f}",
            f"MOOD   {memory.mood.value:+.2f}",
        ]
        for index, label in enumerate(labels):
            image = font(14, bold=True).render(label, False, BLACK)
            surface.blit(image, (self.vibe_window.rect.x + 153,
                                 self.vibe_window.rect.y + 77 + index * 25))
        camera_label = font(10).render(f"Camera: {camera_state}", False, BLACK)
        surface.blit(camera_label, (self.vibe_window.rect.x + 153,
                                    self.vibe_window.rect.y + 153))
        if debug_enabled:
            hint = font(10).render("F1: debug lock toggle", False, BLACK)
            surface.blit(hint, (self.vibe_window.rect.x + 153,
                                self.vibe_window.rect.y + 168))
        cam = font(10).render(camera_message[:48], False, BLACK)
        surface.blit(cam, (self.vibe_window.rect.x + 12, self.vibe_window.rect.bottom - 21))

        self._draw_taskbar(surface, smile_status, camera_state)
        if state in {"interrogate", "thinking"}:
            speaker = selected or "your file"
            self._draw_conversation_dialog(
                surface, state, selected, excuse_input, now, speaker,
                chat_messages or [], chat_scroll, round_label, chat_access_granted,
            )
        elif state in {"verdict", "open"}:
            speaker = selected or "your file"
            self._draw_dialog(surface, state, selected, excuse_input, reply, now, speaker)
        elif state == "accepted":
            self._draw_acceptance_dialog(surface)
        elif state == "error":
            self._draw_error_dialog(surface, error_message)
        if locked and self.vibe_dialog_state != "unlocked":
            self._draw_vibe_dialog(surface, camera_state, camera_message)
        self._draw_context_menu(surface)
        if debug_enabled:
            self._draw_debug_hud(surface, vision)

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

    def _draw_dialog(self, surface, state, selected, excuse_input, reply, now,
                     speaker: str = "your file") -> None:
        rect = self.dialog_rect(state)
        draw_window(surface, rect, {
            "interrogate": f"Message from {speaker}",
            "thinking": f"Message from {speaker}",
            "verdict": f"Message from {speaker}",
            "open": f"Notepad - {selected or 'File'}",
        }[state])
        content = pygame.Rect(rect.x + 16, rect.y + 40, rect.width - 32, rect.height - 57)
        pygame.draw.rect(surface, WHITE, content)
        draw_bevel(surface, content, raised=False)
        if state == "interrogate":
            surface.blit(font(15).render("Answer the file's question to unlock it:", False, BLACK),
                         (content.x + 12, content.y + 10))
            question_width = content.width - 24
            question_lines = 1
            current = ""
            for word in str(reply).split():
                candidate = f"{current} {word}".strip()
                if font(14).size(candidate)[0] > question_width and current:
                    question_lines += 1
                    current = word
                else:
                    current = candidate
            self._draw_wrapped(surface, reply, content.x + 12, content.y + 34,
                               question_width, font_size=14)
            prompt_y = content.y + 36 + question_lines * 18
            surface.blit(font(14).render("Your answer (300 chars max):", False, BLACK),
                         (content.x + 12, prompt_y))
            excuse_input.draw(surface, pygame.Rect(content.x + 12, prompt_y + 22,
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

    def _draw_conversation_dialog(
        self, surface, state, selected, excuse_input, now, speaker: str,
        messages: list[tuple[str, str]], scroll_offset: int, round_label: str,
        chat_access_granted: bool,
    ) -> None:
        rect = self.dialog_rect(state)
        draw_window(surface, rect, f"Message from {speaker}")
        log_rect = pygame.Rect(rect.x + 16, rect.y + 38, rect.width - 32, 326)
        pygame.draw.rect(surface, WHITE, log_rect)
        draw_bevel(surface, log_rect, raised=False)
        text_rect = pygame.Rect(log_rect.x + 8, log_rect.y + 8,
                                log_rect.width - 25, log_rect.height - 16)
        text_font = font(13)
        line_height = 17
        lines: list[str] = []
        width = text_rect.width
        for name, message in messages:
            remaining = f"{name}: {message}"
            current = ""
            for word in remaining.split():
                candidate = f"{current} {word}".strip()
                if current and text_font.size(candidate)[0] > width:
                    lines.append(current)
                    current = word
                else:
                    current = candidate
            lines.append(current)
            lines.append("")

        visible_lines = max(1, text_rect.height // line_height)
        maximum_scroll = max(0, len(lines) - visible_lines)
        scroll_offset = max(0, min(scroll_offset, maximum_scroll))
        first_line = max(0, len(lines) - visible_lines - scroll_offset)
        visible = lines[first_line:first_line + visible_lines]
        previous_clip = surface.get_clip()
        surface.set_clip(text_rect)
        for index, line in enumerate(visible):
            if line:
                surface.blit(text_font.render(line, False, BLACK),
                             (text_rect.x, text_rect.y + index * line_height))
        surface.set_clip(previous_clip)

        scrollbar = pygame.Rect(log_rect.right - 15, log_rect.y + 4, 11, log_rect.height - 8)
        pygame.draw.rect(surface, FACE, scrollbar)
        draw_bevel(surface, scrollbar, raised=False)
        thumb_height = max(24, int(scrollbar.height * visible_lines / max(1, len(lines))))
        thumb_range = scrollbar.height - thumb_height
        thumb_y = scrollbar.y + (
            int(thumb_range * (1 - scroll_offset / maximum_scroll))
            if maximum_scroll else thumb_range
        )
        thumb = pygame.Rect(scrollbar.x + 2, thumb_y, scrollbar.width - 4, thumb_height)
        pygame.draw.rect(surface, FACE, thumb)
        draw_bevel(surface, thumb)

        surface.blit(font(12).render(round_label, False, BLACK),
                     (rect.x + 18, rect.y + 372))
        surface.blit(font(13).render("Your answer (300 chars max):", False, BLACK),
                     (rect.x + 18, rect.y + 392))
        input_rect = pygame.Rect(rect.x + 18, rect.y + 412, rect.width - 36, 28)
        excuse_input.draw(surface, input_rect, now)
        footer = "ENTER: send    ESC / X: end failed attempt"
        if state == "thinking":
            footer = "Waiting for file response...    ESC / X: end failed attempt"
        elif not chat_access_granted:
            footer = "VIBE CHECK REQUIRED BEFORE SENDING"
        surface.blit(font(11).render(footer, False, BLACK),
                     (rect.x + 18, rect.bottom - 18))

    def _draw_error_dialog(self, surface: pygame.Surface, error_message: str) -> None:
        rect = self.dialog_rect("error")
        draw_window(surface, rect, "Program Error")
        pygame.draw.circle(surface, MAROON, (rect.x + 36, rect.y + 76), 14)
        pygame.draw.line(surface, WHITE, (rect.x + 30, rect.y + 70),
                         (rect.x + 42, rect.y + 82), 3)
        pygame.draw.line(surface, WHITE, (rect.x + 42, rect.y + 70),
                         (rect.x + 30, rect.y + 82), 3)
        message = "The Folder Service encountered an error:"
        surface.blit(font(15).render(message, False, BLACK), (rect.x + 62, rect.y + 50))
        self._draw_wrapped(surface, error_message[:240], rect.x + 62, rect.y + 78,
                           rect.width - 82, font_size=13)
        ok_rect = pygame.Rect(rect.right - 108, rect.bottom - 42, 84, 26)
        pygame.draw.rect(surface, FACE, ok_rect)
        draw_bevel(surface, ok_rect)
        label = font(13).render("OK", False, BLACK)
        surface.blit(label, label.get_rect(center=ok_rect.center))
        surface.blit(font(11).render("ESC to close", False, BLACK),
                     (rect.x + 16, rect.bottom - 32))

    def _draw_acceptance_dialog(self, surface: pygame.Surface) -> None:
        rect = self.dialog_rect("accepted")
        draw_window(surface, rect, "Access Granted")
        content = pygame.Rect(rect.x + 16, rect.y + 38, rect.width - 32, rect.height - 54)
        pygame.draw.rect(surface, WHITE, content)
        draw_bevel(surface, content, raised=False)
        pygame.draw.circle(surface, OLIVE, (content.x + 34, content.y + 37), 14)
        pygame.draw.line(surface, WHITE, (content.x + 27, content.y + 37),
                         (content.x + 32, content.y + 42), 3)
        pygame.draw.line(surface, WHITE, (content.x + 32, content.y + 42),
                         (content.x + 42, content.y + 31), 3)
        surface.blit(font(16, bold=True).render("Pleading accepted.", False, BLACK),
                     (content.x + 61, content.y + 22))
        self._draw_wrapped(
            surface,
            "You have successfully pleased a folder. Try not to look so triumphant.",
            content.x + 61, content.y + 52, content.width - 78, font_size=14,
        )
        self._draw_wrapped(
            surface, self.acceptance_details, content.x + 61, content.y + 116,
            content.width - 78, font_size=12,
        )
        ok_rect = pygame.Rect(rect.right - 108, rect.bottom - 42, 84, 26)
        pygame.draw.rect(surface, FACE, ok_rect)
        draw_bevel(surface, ok_rect)
        label = font(13).render("OK", False, BLACK)
        surface.blit(label, label.get_rect(center=ok_rect.center))
        surface.blit(font(11).render("ENTER / ESC to return", False, BLACK),
                     (rect.x + 16, rect.bottom - 32))

    @staticmethod
    def _draw_wrapped(surface, text, x, y, width, font_size: int = 15) -> None:
        current = ""
        line_height = font_size + 5
        for word in str(text).split():
            candidate = f"{current} {word}".strip()
            if font(font_size).size(candidate)[0] > width and current:
                surface.blit(font(font_size).render(current, False, BLACK), (x, y))
                y += line_height
                current = word
            else:
                current = candidate
        if current:
            surface.blit(font(font_size).render(current, False, BLACK), (x, y))

    def _draw_vibe_dialog(self, surface, camera_state: str, camera_message: str) -> None:
        surface.blit(self.lock_dither, (0, 0))
        rect = pygame.Rect((self.width - 370) // 2, (self.height - 170) // 2, 370, 170)
        draw_window(surface, rect, "Vibe Check")
        now = time.monotonic()
        if self.vibe_dialog_state == "checking":
            label_text = "Checking vibes..."
            elapsed = max(0.0, now - self.check_started)
        else:
            label_text = self.failure_text or "Vibe check failed."
            elapsed = MIN_CHECK_SECONDS
        label = font(16).render(label_text, False, BLACK)
        surface.blit(label, label.get_rect(center=(rect.centerx, rect.y + 65)))
        if self.vibe_dialog_state == "failed":
            pygame.draw.circle(surface, MAROON, (rect.x + 34, rect.y + 64), 10)
            pygame.draw.line(surface, WHITE, (rect.x + 30, rect.y + 60), (rect.x + 38, rect.y + 68), 2)
            pygame.draw.line(surface, WHITE, (rect.x + 38, rect.y + 60), (rect.x + 30, rect.y + 68), 2)
        bar = pygame.Rect(rect.x + 28, rect.y + 94, rect.width - 56, 16)
        pygame.draw.rect(surface, WHITE, bar)
        draw_bevel(surface, bar, raised=False)
        amount = min(1.0, elapsed / MIN_CHECK_SECONDS)
        pygame.draw.rect(surface, NAVY, (bar.x + 2, bar.y + 2, int((bar.width - 4) * amount), bar.height - 4))
        if self.vibe_dialog_state == "failed":
            button = self._vibe_dialog_ok_rect()
            pygame.draw.rect(surface, FACE, button)
            draw_bevel(surface, button)
            label = font(12).render("Continue Anyway", False, BLACK)
            surface.blit(label, label.get_rect(center=button.center))

    def _draw_debug_hud(self, surface: pygame.Surface, vision) -> None:
        age = getattr(vision, "frame_age_ms", None)
        age_text = "n/a" if age is None else f"{age:.0f} ms"
        gate = getattr(vision, "gate", None)
        mouth_threshold = getattr(gate, "mouth_threshold", 0.0)
        eyes_threshold = getattr(gate, "eyes_threshold", 0.0)
        state = f"{self.vibe_dialog_state.upper()} / {getattr(vision, 'current_state', 'LOCKED')}"
        error = getattr(vision, "last_exception_text", "") or "none"
        error_lines = [error[index:index + 72] for index in range(0, min(len(error), 144), 72)] or ["none"]
        lines = [
            f"Camera: {getattr(vision, 'camera_state', 'MISSING')}",
            f"Frame age: {age_text}",
            f"Face present: {'yes' if getattr(vision, 'face_present', False) else 'no'}",
            f"Mouth: {getattr(vision, 'score', 0.0):.3f}",
            f"Eyes: {getattr(vision, 'quality', 0.0):.3f}",
            f"T_MOUTH: {mouth_threshold:.3f}    T_EYES: {eyes_threshold:.3f}",
            f"Hold timer: {getattr(vision, 'hold_elapsed', 0.0):.2f} s",
            f"MIN_CHECK_SECONDS: {MIN_CHECK_SECONDS:.2f} s",
            f"SMILE_HOLD_SECONDS: {SMILE_HOLD_SECONDS:.2f} s",
            f"MAX_CHECK_SECONDS: {MAX_CHECK_SECONDS:.2f} s",
            f"Retry delay: {RETRY_CHECK_SECONDS:.2f} s",
            f"State: {state}",
            f"Last detector exception: {error_lines[0]}",
        ]
        lines.extend(error_lines[1:])
        rect = pygame.Rect(8, 8, 520, max(194, 20 + len(lines) * 17))
        pygame.draw.rect(surface, FACE, rect)
        draw_bevel(surface, rect)
        for index, line in enumerate(lines):
            surface.blit(font(12, mono=True).render(line, False, BLACK),
                         (rect.x + 12, rect.y + 10 + index * 17))
