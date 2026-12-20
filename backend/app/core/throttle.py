"""Bound password work per peer for the single-worker foundation deployment."""
from collections import OrderedDict
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request


class LoginThrottle:
    def __init__(self):
        self.buckets = OrderedDict()
        self.lock = Lock()

    def check(self, request: Request):
        peer = request.client.host if request.client else "local"
        now = monotonic()
        with self.lock:
            start, count = self.buckets.get(peer, (now, 0))
            if now - start >= 60:
                start, count = now, 0
            if count >= 20:
                raise HTTPException(429, "Too many authentication requests", headers={"Retry-After": "60"})
            self.buckets[peer] = (start, count + 1)
            self.buckets.move_to_end(peer)
            if len(self.buckets) > 4096:
                self.buckets.popitem(last=False)
