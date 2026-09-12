"""Bounded, process-local encounters. Deploy with one API worker."""
from dataclasses import dataclass, field
from secrets import token_urlsafe
from threading import RLock
from time import monotonic

from env.mahoraga_env import MahoragaEnv


@dataclass
class Encounter:
    env: MahoragaEnv
    revision: int = 0
    touched: float = field(default_factory=monotonic)
    lock: RLock = field(default_factory=RLock)


class EncounterStore:
    def __init__(self, capacity=1024, ttl=3600):
        self.capacity = capacity
        self.ttl = ttl
        self.items = {}
        self.lock = RLock()

    def create(self, difficulty, seed=None):
        with self.lock:
            now = monotonic()
            for key, item in list(self.items.items()):
                if now - item.touched > self.ttl:
                    del self.items[key]
            if len(self.items) >= self.capacity:
                raise OverflowError("Encounter capacity reached")
            token = token_urlsafe(32)
            item = Encounter(MahoragaEnv(difficulty=difficulty))
            item.env.reset(seed=seed)
            self.items[token] = item
            return token, item

    def get(self, token):
        with self.lock:
            item = self.items.get(token)
            if item is None:
                return None
            if monotonic() - item.touched > self.ttl:
                del self.items[token]
                return None
            item.touched = monotonic()
            return item
