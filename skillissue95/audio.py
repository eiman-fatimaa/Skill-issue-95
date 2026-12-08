from __future__ import annotations

import math
import struct
import wave
from pathlib import Path


class Audio:
    def __init__(self) -> None:
        self.enabled = False
        self.sounds = {}
        try:
            import pygame
            pygame.mixer.init()
            self.enabled = True
            for name, frequency in {"success": 880, "error": 220, "ding": 660, "glitch": 150}.items():
                self.sounds[name] = self._beep(pygame, frequency)
        except Exception:
            self.enabled = False

    @staticmethod
    def _beep(pygame, frequency: int):
        sample_rate, duration = 22050, 0.12
        frames = bytearray()
        for index in range(int(sample_rate * duration)):
            envelope = 1 - index / (sample_rate * duration)
            value = int(6500 * envelope * math.sin(2 * math.pi * frequency * index / sample_rate))
            frames.extend(struct.pack("<h", value))
        return pygame.mixer.Sound(buffer=bytes(frames))

    def play(self, name: str) -> None:
        if self.enabled and name in self.sounds:
            try:
                self.sounds[name].play()
            except Exception:
                self.enabled = False
