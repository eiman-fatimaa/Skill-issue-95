from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import pygame

from .audio import Audio
from .brain import AIBrain
from .bus import (
    BrainFailure, BrainTurnResult, CameraStatus, EventBus, LogLine, SmileUpdate,
)
from .config import DIFFICULTY_DEFAULT, FPS, HEIGHT, TITLE, WIDTH
from .interrogation import InterrogationSession
from .llm import make_llm
from .memory import FileMemory
from .physics import World
from .sandbox import FileSandbox, SandboxError
from .ui.desktop import Desktop
from .ui.fx import Effects
from .ui.theme import BLACK, FACE, MAROON, NAVY, OLIVE, TEAL, WHITE, draw_window, font
from .ui.widgets import TextInput
from .vision import VisionWorker

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

def _draw_splash(screen: pygame.Surface, elapsed: float) -> None:
    screen.fill(TEAL)
    title = font(38, bold=True).render("Skill Issue 95", False, WHITE)
    screen.blit(title, title.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 45)))
    bar = pygame.Rect(WIDTH // 2 - 130, HEIGHT // 2 + 15, 260, 22)
    pygame.draw.rect(screen, FACE, bar)
    pygame.draw.rect(screen, BLACK, bar, 2)
    pygame.draw.rect(screen, NAVY, (bar.x + 3, bar.y + 3,
                                   int((bar.width - 6) * min(1.0, elapsed / 2)), bar.height - 6))
    screen.blit(font(14).render("Starting Folder Service...", False, WHITE),
                (bar.x, bar.bottom + 14))


def main() -> None:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--debug", action="store_true")
    args, _ = parser.parse_known_args(sys.argv[1:])
    debug_enabled = args.debug
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(TITLE)
    clock = pygame.time.Clock()
    try:
        pygame.scrap.init()
    except pygame.error:
        pass

    bus = EventBus()
    sandbox = FileSandbox()
    memory = FileMemory()
    for name in sandbox.list():
        memory.get(name, name)
    brain = AIBrain(bus, sandbox, memory, make_llm())
    vision = VisionWorker(bus)
    vision.start()
    desktop = Desktop(WIDTH, HEIGHT)
    world = World(WIDTH, HEIGHT, difficulty=DIFFICULTY_DEFAULT)
    effects = Effects()
    audio = Audio()
    text_input = TextInput()
    scanlines = False
    lock_override = False
    camera_message = "Checking camera..."
    smile_status, smile_score = "NONE", 0.0
    camera_state = "MISSING"
    state = "boot"
    opened_file_name = ""
    opened_file_text = ""
    interrogation = InterrogationSession()
    started = time.monotonic()
    bsod_started = 0.0
    last_warning = False
    start_menu = False
    last_frame = started
    running = True
    llm_ready = brain.llm is not None
    desktop.log("Folder Service ready. Sandbox: sandbox_files")
    desktop.log("LLM provider configured" if llm_ready else "Offline Folder Service active")
    def sync_world() -> None:
        current_files = sandbox.list()
        known_names = {record.name for record in memory.records.values()}
        for name in current_files:
            if name not in known_names:
                memory.get(name, name)
        pairs = []
        for record in memory.records.values():
            record.hidden = record.name not in current_files
            if not record.hidden:
                pairs.append((record.original_name, record.name))
        world.replace(pairs)
        world.mood = memory.mood.value

    def close_conversation() -> None:
        active = interrogation.state in {"interrogate", "thinking"}
        key = interrogation.selected_key
        interrogation.close(brain)
        if active:
            record = memory.records.get(key) if key else None
            if record:
                record.attempts += 1
            desktop.log("Interrogation abandoned; counted as a failed attempt.", "warning")

    sync_world()

    try:
        while running:
            now_time = time.monotonic()
            dt = min(now_time - last_frame, 0.1)
            last_frame = now_time
            now_ticks = pygame.time.get_ticks()
            mouse = pygame.mouse.get_pos()

            if state == "boot" and now_time - started >= 2.0:
                state = "desktop"
                desktop.start_checking(now_time)
            if state == "bsod" and now_time - bsod_started >= 1.6:
                sandbox.reset()
                memory.reset()
                for name in sandbox.list():
                    memory.get(name, name)
                interrogation.close(brain)
                state = "desktop"
                sync_world()
                desktop.log("System restored from pristine sandbox backup")

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                    continue
                if event.type == pygame.MOUSEWHEEL and state in {"interrogate", "thinking"}:
                    interrogation.scroll(event.y)
                    continue
                if desktop.handle_dialog_close_event(event, state):
                    if state == "accepted":
                        state = "open"
                    elif state == "open":
                        state = "desktop"
                    else:
                        close_conversation()
                        state = interrogation.state
                    continue
                if (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
                        and state == "accepted"):
                    state = "open"
                    continue
                if (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
                        and state in {"interrogate", "thinking", "error"}):
                    close_conversation()
                    state = interrogation.state
                    start_menu = False
                    continue
                if desktop.handle_vibe_dialog_event(event, now_time):
                    continue
                if desktop.handle_menu_event(
                        event, world, state,
                        locked=(state == "desktop" and not lock_override
                                and desktop.vibe_dialog_state != "unlocked")):
                    continue
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_F12:
                        brain.cancel_pending()
                        close_conversation()
                        state, bsod_started = "bsod", time.monotonic()
                        audio.play("glitch")
                        continue
                    if event.key == pygame.K_F1:
                        lock_override = not lock_override
                        desktop.log(f"Vibe lock {'bypassed' if lock_override else 'enabled'}")
                        continue
                    if event.key == pygame.K_F2:
                        if brain.busy:
                            close_conversation()
                        try:
                            action = sandbox.undo_last()
                        except SandboxError as error:
                            action = None
                            desktop.log(f"Undo failed: {error}", "error")
                        if action:
                            if action.kind == "rename":
                                for record in memory.records.values():
                                    if record.name == action.inverse["src"]:
                                        record.name = action.inverse["dst"]
                            elif action.kind in {"hide", "restore"}:
                                for record in memory.records.values():
                                    if record.name == action.args["name"]:
                                        record.hidden = action.kind == "restore"
                            desktop.log(f"Undo: {action.kind}")
                            audio.play("ding")
                            sync_world()
                        else:
                            desktop.log("Undo log is empty")
                        continue
                    if event.key == pygame.K_F3:
                        scanlines = not scanlines
                        continue
                    if event.key == pygame.K_ESCAPE:
                        if state in {"verdict", "open", "about"}:
                            state = "desktop"
                            start_menu = False
                        else:
                            running = False
                        continue
                    if state == "interrogate":
                        if event.key == pygame.K_RETURN:
                            if not lock_override and not vision.access_granted:
                                desktop.log(
                                    "Vibe check required before sending another answer.",
                                    "warning",
                                )
                                continue
                            if interrogation.selected and text_input.text.strip():
                                excuse = text_input.text.strip()
                                if interrogation.submit(
                                        brain, excuse, now=now_time):
                                    desktop.log(
                                        f"> excuse for {interrogation.selected}: {excuse[:50]}"
                                    )
                                    state = interrogation.state
                                    audio.play("ding")
                                else:
                                    desktop.log("Folder Service is busy; please try again shortly.",
                                                "warning")
                            continue
                        text_input.handle_event(event)
                        continue
                    if state == "accepted" and event.key in {
                            pygame.K_RETURN, pygame.K_SPACE}:
                        state = "open"
                        continue
                    if state in {"verdict", "open", "about"} and event.key in {
                            pygame.K_RETURN, pygame.K_SPACE}:
                        state = "desktop"
                        continue
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if (state == "desktop" and desktop.vibe_dialog_state != "unlocked"
                            and desktop.lock_continue_rect().collidepoint(event.pos)):
                        lock_override = True
                        desktop.log("Vibe lock bypassed; continuing to desktop.")
                        continue
                    if state == "about":
                        state = "desktop"
                        continue
                    if start_menu and not pygame.Rect(4, HEIGHT - 220, 205, 180).collidepoint(event.pos):
                        start_menu = False
                    if pygame.Rect(5, HEIGHT - 33, 72, 28).collidepoint(event.pos):
                        start_menu = not start_menu
                        continue
                    if start_menu and pygame.Rect(14, HEIGHT - 124, 184, 32).collidepoint(event.pos):
                        state = "about"
                        start_menu = False
                        continue
                if desktop.handle_window_event(event):
                    continue
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if (state == "desktop" and not start_menu
                            and not (not lock_override
                                     and desktop.vibe_dialog_state != "unlocked")):
                        if desktop.vibe_window.rect.collidepoint(event.pos):
                            continue
                        body = world.body_at(*event.pos)
                        if body:
                            record = memory.records.get(body.key)
                            if record:
                                interrogation.open(
                                    record.name, body.key, record.trust,
                                )
                                text_input = TextInput()
                                desktop.log(f"Conversation started with {record.name}.")
                                state = interrogation.state
                                audio.play("ding")
            for event in bus.drain():
                if isinstance(event, CameraStatus):
                    camera_message = event.message
                    camera_state = event.state
                    desktop.log(event.message)
                elif isinstance(event, SmileUpdate):
                    smile_status, smile_score = event.status, event.score
                elif isinstance(event, BrainTurnResult):
                    verdict_key = interrogation.selected_key
                    if interrogation.handle_event(event):
                        state = interrogation.state
                        categories = ", ".join(
                            f"{category}={score:.2f}"
                            for category, score in event.scores.items()
                        )
                        desktop.log(
                            f"provider={event.provider} model={event.model} "
                            f"turn={event.turn_number}/{event.total_turns} "
                            f"trust_change={event.trust_change:+.3f} trust={event.trust:.2f} "
                            f"categories={categories}"
                        )
                        body = next((item for item in world.bodies
                                     if item.key == verdict_key), None)
                        if body and event.trust_change:
                            points = f"{event.trust_change:+.3f}".rstrip("0").rstrip(".")
                            effects.float_text(
                                body.x, body.y - 36, f"{points} TRUST",
                                color=WHITE if event.trust_change > 0 else MAROON,
                            )
                        for action in event.actions:
                            desktop.log(f"Sandbox action: {action}", "action")
                        if event.final:
                            impact = (body.x, body.y) if body else None
                            effects.trigger_shake(7 if not event.unlock else 2)
                            audio.play("success" if event.unlock else "error")
                            desktop.log(("OPEN: " if event.unlock else "REFUSED: ") + event.reply)
                            sync_world()
                            if event.actions and impact:
                                effects.burst(*impact, color=MAROON)
                            if event.unlock:
                                opened_file_name = event.file
                                if Path(event.file).suffix.lower() in {".txt", ".md"}:
                                    try:
                                        opened_file_text = sandbox.read_text(event.file)
                                    except SandboxError as error:
                                        opened_file_text = (
                                            f"Access granted, but the preview failed: {error}"
                                        )
                                        desktop.log(
                                            f"Could not preview {event.file}: {error}", "error",
                                        )
                                else:
                                    opened_file_text = (
                                        "Access granted. This file has no text preview."
                                    )
                                scored = ", ".join(
                                    f"{category.title()} {score:.2f}"
                                    for category, score in event.scores.items()
                                    if score > 0
                                )
                                desktop.acceptance_details = (
                                    f"Scores: {scored or 'none'} | "
                                    f"Trust {event.trust_change:+.3f}"
                                )
                                state = "accepted"
                        else:
                            text_input = TextInput()
                elif isinstance(event, BrainFailure):
                    if interrogation.handle_event(event):
                        state = interrogation.state
                        desktop.log(
                            f"Interrogation worker failed: {event.message}", "error"
                        )
                elif isinstance(event, LogLine):
                    desktop.log(event.text, event.kind)

            offline_reply = interrogation.check_timeout(brain, now_time)
            if offline_reply is not None:
                state = interrogation.state
                text_input = TextInput()
                desktop.log(f"Interrogation timed out; offline reply: {offline_reply}", "warning")

            access_granted = vision.access_granted
            if (not lock_override and not access_granted
                    and state in {"verdict", "open"}):
                close_conversation()
                state = interrogation.state

            desktop.update_vibe_dialog(now_time, access_granted)
            locked = (
                state == "desktop" and not lock_override
                and desktop.vibe_dialog_state != "unlocked"
            )

            if memory.mood.value >= 1.0 and state != "bsod":
                close_conversation()
                state, bsod_started = "bsod", time.monotonic()
            if memory.mood.value > 0.8 and not last_warning:
                desktop.log("FINAL WARNING: the Folder Service has had enough.", "warning")
                last_warning = True
            elif memory.mood.value < 0.7:
                last_warning = False
            world.mood = memory.mood.value
            world.update(dt, mouse, frozen=state != "desktop")
            effects.update(dt)

            if state == "boot":
                _draw_splash(screen, now_time - started)
            elif state == "bsod":
                effects.draw_bsod(screen, now_time - bsod_started)
            else:
                display_name = (
                    opened_file_name if state in {"accepted", "open"}
                    else interrogation.selected
                )
                display_reply = opened_file_text if state == "open" else interrogation.reply
                desktop.draw(
                    screen, world, memory, sandbox, vision, state, display_name,
                    smile_status, smile_score, text_input, display_reply,
                    camera_message, now_ticks, locked,
                    camera_state=camera_state, debug_enabled=debug_enabled,
                    error_message=interrogation.error_message or "",
                    chat_messages=interrogation.messages,
                    chat_scroll=interrogation.scroll_offset,
                    round_label=interrogation.round_label,
                    chat_access_granted=lock_override or access_granted,
                )
                if start_menu:
                    menu = pygame.Rect(4, HEIGHT - 220, 205, 180)
                    pygame.draw.rect(screen, FACE, menu)
                    from .ui.theme import draw_bevel
                    draw_bevel(screen, menu)
                    pygame.draw.rect(screen, NAVY, (menu.x + 6, menu.y + 6, 34, menu.height - 12))
                    screen.blit(font(15, bold=True).render("Skill Issue 95", False, WHITE),
                                (menu.x + 49, menu.y + 14))
                    screen.blit(font(14).render("About Skill Issue 95", False, BLACK),
                                (menu.x + 48, menu.y + 101))
                if state == "about":
                    about = pygame.Rect(290, 260, 445, 190)
                    draw_window(screen, about, "About Skill Issue 95")
                    about_lines = [
                        "Skill Issue 95, Version 4.10.1998.",
                        "Copyright (c) Nobody.",
                        "This product is licensed to: You, apparently.",
                    ]
                    for index, line in enumerate(about_lines):
                        screen.blit(font(15).render(line, False, BLACK),
                                    (about.x + 24, about.y + 52 + index * 27))
                    screen.blit(font(12).render("ENTER / ESC to close", False, BLACK),
                                (about.x + 24, about.bottom - 30))
                effects.draw(screen, scanlines)

            offset = effects.offset()
            if offset != (0, 0) and state not in {"boot", "bsod"}:
                frame = screen.copy()
                screen.fill(TEAL)
                screen.blit(frame, offset)
            pygame.display.flip()
            clock.tick(FPS)
    finally:
        brain.cancel_pending()
        vision.stop()
        pygame.quit()


if __name__ == "__main__":
    main()
