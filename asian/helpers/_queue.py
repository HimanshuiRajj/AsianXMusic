# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AsianXMusic (based on AnonXMusic)


import random
from collections import defaultdict, deque
from typing import Union

from ._dataclass import Media, Track

MediaItem = Union[Media, Track]


class Queue:
    def __init__(self):
        self.queues: dict[int, deque[MediaItem]] = defaultdict(deque)
        self.history: dict[int, deque[str]] = defaultdict(lambda: deque(maxlen=200))
        # clear() hone par badalta hai: purana autoplay search naye session mein na ghuse
        self.epoch: dict[int, int] = defaultdict(int)

    def add(self, chat_id: int, item: MediaItem) -> int:
        """Add an item and return its position. User ke gaane autoplay se aage lagte hain."""
        q = self.queues[chat_id]
        if not item.auto:
            for i in range(1, len(q)):
                if q[i].auto:
                    q.insert(i, item)
                    return i
        q.append(item)
        return len(q) - 1

    def user_count(self, chat_id: int) -> int:
        return sum(not i.auto for i in self.queues[chat_id])

    def check_item(self, chat_id: int, item_id: str) -> tuple[int, MediaItem | None]:
        """Check if an item with the given ID exists in the queue."""
        pos, track = next(
            (
                (i, track)
                for i, track in enumerate(list(self.queues[chat_id]))
                if track.id == item_id
            ),
            (-1, None),
        )
        return pos, track

    def force_add(
        self, chat_id: int, item: MediaItem, remove: int | bool = False
    ) -> None:
        """Replace the currently playing item with a new one."""
        self.remove_current(chat_id)
        self.queues[chat_id].appendleft(item)
        if remove:
            self.queues[chat_id].rotate(-remove)
            self.queues[chat_id].popleft()
            self.queues[chat_id].rotate(remove)

    def get_current(self, chat_id: int) -> MediaItem | None:
        """Return the currently playing item (first in queue), if any."""
        return self.queues[chat_id][0] if self.queues[chat_id] else None

    def get_next(self, chat_id: int, check: bool = False) -> MediaItem | None:
        """Remove current item and return the next one, or None if empty."""
        if not self.queues[chat_id]:
            return None
        if check:
            return self.queues[chat_id][1] if len(self.queues[chat_id]) > 1 else None

        self.queues[chat_id].popleft()
        return self.queues[chat_id][0] if self.queues[chat_id] else None

    def get_queue(self, chat_id: int) -> list[MediaItem]:
        """Return the full queue including the currently playing item."""
        return list(self.queues[chat_id])

    def remove_current(self, chat_id: int) -> None:
        """Remove the currently playing item only (if exists)."""
        if self.queues[chat_id]:
            self.queues[chat_id].popleft()

    def clear(self, chat_id: int) -> None:
        """Clear the entire queue."""
        self.epoch[chat_id] += 1
        self.queues[chat_id].clear()

    def shuffle(self, chat_id: int) -> bool:
        """Current track chhod kar baaki queue ko mix karo."""
        items = list(self.queues[chat_id])
        if len(items) < 3:
            return False
        rest = items[1:]
        random.shuffle(rest)
        self.queues[chat_id] = deque([items[0], *rest])
        return True

    def drop(self, chat_id: int, count: int) -> bool:
        """Current ke baad ke `count` tracks hata do (/skip N)."""
        if count < 1 or len(self.queues[chat_id]) <= count:
            return False
        current = self.queues[chat_id].popleft()
        for _ in range(count):
            self.queues[chat_id].popleft()
        self.queues[chat_id].appendleft(current)
        return True

    def remove_at(self, chat_id: int, pos: int) -> MediaItem | None:
        """Upcoming track hatao. pos 1 = agla gaana (current nahi hatta)."""
        q = self.queues[chat_id]
        if not 0 < pos < len(q):
            return None
        item = q[pos]
        del q[pos]
        return item

    def move(self, chat_id: int, src: int, dst: int) -> MediaItem | None:
        q = self.queues[chat_id]
        if not (0 < src < len(q) and 0 < dst < len(q)):
            return None
        item = q[src]
        del q[src]
        q.insert(dst, item)
        return item

    def clear_upcoming(self, chat_id: int) -> list[MediaItem]:
        items = list(self.queues[chat_id])
        self.queues[chat_id] = deque(items[:1])
        return items[1:]

    def in_use(self, file_path: str) -> bool:
        return any(i.file_path == file_path for q in self.queues.values() for i in q)
