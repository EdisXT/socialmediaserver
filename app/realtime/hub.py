"""One hub per ASGI event loop. All membership and queue operations are
synchronous on that loop, so they never hold a lock across network I/O.
"""
import asyncio
from collections import Counter, defaultdict, deque
from time import monotonic

from .events import Created, Read


class Hub:
    def __init__(self):
        self.ready = False
        self.clients = defaultdict(set)
        self.addresses = Counter()
        self.attempts = deque()
        self.pending = 0

    def reserve(self, address: str) -> bool:
        now = monotonic()
        while self.attempts and self.attempts[0][0] <= now - 60:
            self.attempts.popleft()
        if (self.pending >= 32 or self.addresses.total() >= 500 or self.addresses[address] >= 20
                or len(self.attempts) >= 1200
                or sum(ip == address for _, ip in self.attempts) >= 60):
            return False
        self.attempts.append((now, address))
        self.addresses[address] += 1
        self.pending += 1
        return True

    def register(self, user_id: int):
        if not self.ready or len(self.clients[user_id]) >= 5:
            return None
        queue = asyncio.Queue(maxsize=32)
        self.clients[user_id].add(queue)
        self.pending -= 1
        return queue

    def release(self, address, user_id, queue):
        if queue is None:
            self.pending -= 1
        else:
            self.clients[user_id].discard(queue)
            if not self.clients[user_id]:
                del self.clients[user_id]
        self.addresses[address] -= 1
        if not self.addresses[address]:
            del self.addresses[address]

    @staticmethod
    def invalidate(queue):
        while not queue.empty():
            queue.get_nowait()
        queue.put_nowait(None)

    def dispatch(self, event: Created | Read):
        for user_id in set(event.participants):
            for queue in self.clients.get(user_id, ()):
                if queue.full():
                    self.invalidate(queue)
                else:
                    queue.put_nowait(event)

    def offline(self):
        self.ready = False
        for sockets in self.clients.values():
            for queue in sockets:
                self.invalidate(queue)
