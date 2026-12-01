"""실패 횟수 제한: 짧은 시간에 여러 번 틀리면 잠시 막아요.

초대 코드처럼 '맞히면 들어갈 수 있는 값'은 프로그램으로 계속 찔러 보면(무작위 대입)
언젠가 맞을 수 있어요. 그래서 틀린 횟수를 세다가 너무 많으면 잠깐 시도를 막아요.

- 서버 메모리에 기록해요. 서버를 다시 켜면 기록이 지워지지만, 막는 시간이 짧아서 괜찮아요.
- 서버 프로세스가 하나일 때를 기준으로 만들었어요. 여러 대로 늘리면 Redis 같은 공용 저장소가 필요해요.
"""
from __future__ import annotations

import ipaddress
import threading
import time
from collections import defaultdict, deque


class FailureLimiter:
    """사용법
        wait = limiter.try_attempt(key)   # 0 이면 통과(일단 '실패 1번'으로 미리 적어 둬요)
        ... 확인해 보니 맞았으면 → limiter.forgive(key)  (미리 적은 실패를 지워요)

    왜 미리 적나요? '확인 → 틀리면 기록' 순서로 하면, 요청 수십 개를 동시에 보냈을 때
    기록이 남기 전에 전부 확인 단계를 통과해 버려요. 그래서 확인과 기록을 한 번에(자물쇠 안에서) 해요.
    """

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

    def try_attempt(self, key: str) -> int:
        """막혀 있으면 몇 초 뒤에 다시 시도할 수 있는지 돌려줘요.
        막혀 있지 않으면 이번 시도를 '실패'로 미리 적고 0을 돌려줘요."""
        now = time.monotonic()
        with self._lock:
            q = self._recent(key, now)
            if len(q) >= self.max_failures:
                return max(1, int(self.window - (now - q[0])) + 1)
            q.append(now)
            return 0

    def forgive(self, key: str) -> None:
        """맞았을 때: 미리 적어 둔 실패 1번을 지워요."""
        with self._lock:
            q = self._fails.get(key)
            if q:
                q.pop()

    def reset(self) -> None:
        """기록 전부 지우기 (테스트용)."""
        with self._lock:
            self._fails.clear()


def client_ip_key(host: str | None) -> str | None:
    """IP 제한에 쓸 이름표. 쓰면 안 되는 주소면 None 을 돌려줘요.

    - IPv6 는 한 집(회선)에 주소가 수십억 개씩 주어져서 주소를 바꿔 가며 피할 수 있어요.
      그래서 앞부분(/64, 보통 한 회선)을 같은 사람으로 묶어요.
    - 127.0.0.1 이나 사설 주소(10.x, 192.168.x …)는 대부분 '진짜 사용자'가 아니라
      앞단 프록시(cloudflared, Render 등)의 주소예요. 이걸로 막으면 모든 사용자가
      한꺼번에 막히니까 IP 제한을 건너뛰어요. (진짜 IP 를 받는 법은 README 참고)
    """
    if not host:
        return None
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return f"ip:{host}"        # IP 모양이 아닌 이름(테스트 클라이언트 등)은 그대로 써요
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_unspecified:
        return None
    if isinstance(ip, ipaddress.IPv6Address):
        return f"ip6:{ipaddress.ip_network(f'{ip}/64', strict=False)}"
    return f"ip:{ip}"
