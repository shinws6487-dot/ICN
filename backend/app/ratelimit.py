"""실패 횟수 제한: 짧은 시간에 여러 번 틀리면 잠시 막아요.

초대 코드처럼 '맞히면 들어갈 수 있는 값'은 프로그램으로 계속 찔러 보면(무작위 대입)
언젠가 맞을 수 있어요. 그래서 틀린 횟수를 세다가 너무 많으면 잠깐 시도를 막아요.

- 서버 메모리에 기록해요. 서버를 다시 켜면 기록이 지워지지만, 막는 시간이 짧아서 괜찮아요.
- 서버 프로세스가 하나일 때를 기준으로 만들었어요. 여러 대로 늘리면 Redis 같은 공용 저장소가 필요해요.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class FailureLimiter:
    def __init__(self, max_failures: int, window_seconds: float):
        self.max_failures = max_failures
        self.window = window_seconds
        self._fails: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()   # 요청이 동시에 와도 기록이 꼬이지 않게

    def _recent(self, key: str, now: float) -> deque[float]:
        q = self._fails[key]
        while q and now - q[0] > self.window:   # 오래된 실패는 잊어요
            q.popleft()
        return q

    def retry_after(self, key: str) -> int:
        """막혀 있으면 몇 초 뒤에 다시 시도할 수 있는지, 아니면 0."""
        now = time.monotonic()
        with self._lock:
            q = self._recent(key, now)
            if len(q) < self.max_failures:
                return 0
            return max(1, int(self.window - (now - q[0])) + 1)

    def add_failure(self, key: str) -> None:
        with self._lock:
            self._recent(key, time.monotonic()).append(time.monotonic())

    def reset(self) -> None:
        """기록 전부 지우기 (테스트용)."""
        with self._lock:
            self._fails.clear()
