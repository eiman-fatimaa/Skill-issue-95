from __future__ import annotations

import argparse
import logging
import sys
import time

import pygame

from .audio import Audio
from .brain import AIBrain
from .bus import (
    BrainThinking, BrainVerdict, CameraStatus, EventBus, LogLine, SmileUpdate,
)
from .config import DIFFICULTY_DEFAULT, FPS, HEIGHT, SANDBOX_PATH, TITLE, WIDTH
from .llm import make_llm
from .memory import FileMemory
from .physics import World
from .personalities import PERSONALITIES, get_personality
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
    parser.add_argument("--force-personality", choices=tuple(PERSONALITIES))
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
    memory = FileMemory(force_personality=args.force_personality)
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
    selected: str | None = None
    selected_key: str | None = None
    reply = ""
    started = time.monotonic()
    bsod_started = 0.0
    last_warning = False
    ignore_brain_results = False
    start_menu = False
    last_frame = started
    running = True
    llm_ready = brain.llm is not None
    desktop.log("Folder Service ready. Sandbox: sandbox_files")
    desktop.log("LLM provider connected" if llm_ready else "Offline Folder Service active")
    if args.force_personality:
        desktop.log(f"Debug: all files assigned to {args.force_personality}.")

    def sync_world() -> None:
        current_files = sandbox.list()
        known_names = {record.name for record in memory.records.values()}
        for name in current_files:
            if name not in known_names:
                memory.get(name, name)
        pairs = []
        personalities = {}
        for record in memory.records.values():
            record.hidden = record.name not in current_files
            if not record.hidden:
                pairs.append((record.original_name, record.name))
                personalities[record.original_name] = record.personality
        world.replace(pairs, personalities=personalities)
        world.mood = memory.mood.value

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
                state = "desktop"
                selected = None
                selected_key = None
                reply = ""
                ignore_brain_results = True
                sync_world()
                desktop.log("System restored from pristine sandbox backup")

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                    continue
                if desktop.handle_vibe_dialog_event(event, now_time):
                    continue
                if desktop.handle_menu_event(
                        event, world, state,
                        locked=(state == "desktop" and not lock_override
                                and not vision.access_granted)):
                    continue
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_F12:
                        brain.cancel_pending()
                        ignore_brain_results = True
                        state, bsod_started = "bsod", time.monotonic()
                        audio.play("glitch")
                        continue
                    if event.key == pygame.K_F1:
                        if debug_enabled:
                            lock_override = not lock_override
                            desktop.log(f"Debug vibe lock {'bypassed' if lock_override else 'enabled'}")
                        continue
                    if event.key == pygame.K_F2:
                        if brain.busy:
                            brain.cancel_pending()
                            ignore_brain_results = True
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
                        if state in {"interrogate", "thinking", "verdict", "open", "about"}:
                            if state == "thinking":
                                brain.cancel_pending()
                                ignore_brain_results = True
                            state = "desktop"
                            selected = None
                            selected_key = None
                            start_menu = False
                        else:
                            running = False
                        continue
                    if state == "interrogate":
                        if event.key == pygame.K_RETURN:
                            if selected and text_input.text.strip():
                                if brain.submit(selected, text_input.text.strip(),
                                                smile_status, smile_score):
                                    desktop.log(f"> excuse for {selected}: {text_input.text.strip()[:50]}")
                                    state = "thinking"
                                    audio.play("ding")
                                else:
                                    desktop.log("Folder Service is busy; please try again shortly.",
                                                "warning")
                            continue
                        text_input.handle_event(event)
                        continue
                    if state in {"verdict", "open", "about"} and event.key in {
                            pygame.K_RETURN, pygame.K_SPACE}:
                        state = "desktop"
                        selected = None
                        selected_key = None
                        continue
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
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
                    if state == "desktop" and not start_menu and not (not lock_override and not vision.access_granted):
                        if desktop.vibe_window.rect.collidepoint(event.pos):
                            continue
                        body = world.body_at(*event.pos)
                        if body:
                            record = memory.records.get(body.key)
                            if record:
                                selected = record.name
                                selected_key = body.key
                                persona = get_personality(record.personality)
                                reply = f"{persona.display_name}: {persona.opening_questions[0]}"
                                text_input = TextInput()
                                personality = PERSONALITIES[record.personality]
                                desktop.log(f"{personality.display_name} assigned to {record.name}.")
                                state = "interrogate"
                                audio.play("ding")
            for event in bus.drain():
                if isinstance(event, CameraStatus):
                    camera_message = event.message
                    camera_state = event.state
                    desktop.log(event.message)
                elif isinstance(event, SmileUpdate):
                    smile_status, smile_score = event.status, event.score
                elif isinstance(event, BrainThinking):
                    if not ignore_brain_results:
                        state = "thinking"
                elif isinstance(event, BrainVerdict):
                    if not ignore_brain_results:
                        target = memory.records.get(selected_key) if selected_key else None
                        body = next((item for item in world.bodies
                                     if item.key == selected_key), None)
                        impact = (body.x, body.y) if body else None
                        reply = event.reply
                        if event.actions:
                            reply += "  (" + "; ".join(event.actions) + ")"
                        if event.unlock:
                            state = "open"
                        else:
                            persona = get_personality(target.personality if target else "sarcastic")
                            attempt = target.attempts if target else 1
                            taunt = persona.ragebait_lines[(attempt - 1) % len(persona.ragebait_lines)]
                            question = persona.opening_questions[attempt % len(persona.opening_questions)]
                            reply = f"{persona.display_name}: {taunt} {question}"
                            text_input = TextInput()
                            state = "interrogate"
                        effects.trigger_shake(7 if not event.unlock else 2)
                        audio.play("success" if event.unlock else "error")
                        desktop.log(("< " if event.unlock else "! ") + event.reply)
                        sync_world()
                        if event.actions and impact:
                            color = {
                                "savvy": NAVY, "jolly": OLIVE, "weepy": NAVY,
                                "sarcastic": MAROON,
                            }.get(target.personality if target else "", WHITE)
                            effects.burst(*impact, color=color)
                        if impact:
                            nearby = sorted(
                                (item for item in world.bodies
                                 if item.key != selected_key
                                 and (item.x - impact[0]) ** 2 + (item.y - impact[1]) ** 2 < 230 ** 2),
                                key=lambda item: (item.x - impact[0]) ** 2 + (item.y - impact[1]) ** 2,
                            )
                            if nearby:
                                heckles = {
                                    "savvy": "I saw that coming.",
                                    "jolly": "Great effort, everybody!",
                                    "weepy": "I hope they remember to say sorry.",
                                    "sarcastic": "Truly a historic interaction.",
                                    "showoff": "Watch and learn, pal!",
                                    "hoarder": "Keep your paws off the stash, chief.",
                                    "napper": "Wake me when something interesting happens.",
                                    "copycat": "I was about to say that too.",
                                    "drama_queen": "What a twist! I need a moment!",
                                    "know_it_all": "I knew that would happen.",
                                }
                                witness = memory.records.get(nearby[0].key)
                                if witness:
                                    desktop.log(
                                        f"{witness.personality.title()}: "
                                        f"{heckles.get(witness.personality, 'Not bad. Keep going, pal.')}"
                                    )
                        if event.unlock:
                            try:
                                reply = sandbox.read_text(event.file)
                            except (SandboxError, OSError):
                                pass
                elif isinstance(event, LogLine):
                    desktop.log(event.text, event.kind)

            if ignore_brain_results and not brain.busy:
                ignore_brain_results = False

            desktop.update_vibe_dialog(now_time, (debug_enabled and lock_override)
                                       or vision.access_granted)
            locked = state == "desktop" and not (debug_enabled and lock_override) \
                and not vision.access_granted

            if memory.mood.value >= 1.0 and state != "bsod":
                brain.cancel_pending()
                ignore_brain_results = True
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
                desktop.draw(
                    screen, world, memory, sandbox, vision, state, selected, smile_status,
                    smile_score, text_input, reply, camera_message, now_ticks, locked,
                    camera_state=camera_state, debug_enabled=debug_enabled,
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
