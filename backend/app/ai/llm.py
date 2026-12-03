"""AI 모델 연결 (지금은 Ollama). 수업 16강 '온프레미스 AI'.

Ollama 는 내 PC 에서 돌아가는 AI 서버예요 (기본 주소 http://localhost:11434).
- 답 쓰기:    POST /api/chat   {"model": ..., "messages": [...], "stream": false}
- 숫자로 바꾸기: POST /api/embed  {"model": ..., "input": ["문장1", "문장2"]}

새 패키지 없이 파이썬 기본 도구(urllib)로 HTTP 요청을 보내요.
외부 AI(OpenAI 등)를 붙일 때는 같은 모양(chat, embed, status)의 클래스를 하나 더 만들고 get_client() 에서 골라요.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from .. import config


class AIUnavailable(RuntimeError):
    """AI 서버에 연결할 수 없거나, 모델이 없을 때 (사용자에게 보여 줄 한국어 문장을 담아요)."""


class OllamaClient:
    name = "ollama"

    def __init__(self, base: str, chat_model: str, embed_model: str, timeout: int = 180):
        self.base = base.rstrip("/")
        self.chat_model = chat_model
        self.embed_model = embed_model
        self.timeout = timeout

    def _post(self, path: str, payload: dict, timeout: int | None = None) -> dict:
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as res:
                return json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:200]
            if e.code == 404 and "not found" in detail:
                raise AIUnavailable(
                    f"Ollama 에 '{payload.get('model')}' 모델이 없어요. PC 에서 `ollama pull {payload.get('model')}` 를 실행해 주세요."
                ) from e
            raise AIUnavailable(f"AI 서버가 오류를 돌려줬어요 ({e.code}). 잠시 뒤 다시 시도해 주세요.") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            raise AIUnavailable(
                "PC 의 AI(Ollama)에 연결할 수 없어요. Ollama 가 켜져 있는지 확인해 주세요."
            ) from e

    def chat(self, messages: list[dict]) -> str:
        """대화 목록 → AI 의 답 (글자)."""
        data = self._post("/api/chat", {
            "model": self.chat_model,
            "messages": messages,
            "stream": False,
            # temperature 가 낮을수록 같은 질문에 비슷하게, 근거에 붙어서 답해요.
            "options": {"temperature": 0.3, "num_ctx": 8192},
        })
        return (data.get("message") or {}).get("content", "").strip()

    def embed(self, texts: list[str]) -> list[list[float]]:
        """문장들 → 뜻을 담은 숫자 목록(벡터)들. 뜻이 비슷한 문장은 비슷한 숫자가 돼요 (14강 '임베딩')."""
        data = self._post("/api/embed", {"model": self.embed_model, "input": texts})
        vectors = data.get("embeddings")
        if not vectors or len(vectors) != len(texts):
            raise AIUnavailable("문장을 숫자로 바꾸지 못했어요 (임베딩 모델 확인 필요).")
        return vectors

    def status(self) -> dict:
        """AI 서버가 켜져 있는지, 필요한 모델 두 개가 있는지."""
        try:
            with urllib.request.urlopen(self.base + "/api/tags", timeout=5) as res:
                names = {m.get("name") for m in json.loads(res.read().decode("utf-8")).get("models", [])}
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, ValueError):
            return {"provider": self.name, "ready": False, "message": "PC 의 AI(Ollama)가 꺼져 있어요."}

        def has(model: str) -> bool:
            return model in names or f"{model}:latest" in names

        missing = [m for m in (self.chat_model, self.embed_model) if not has(m)]
        return {
            "provider": self.name,
            "ready": not missing,
            "chat_model": self.chat_model,
            "embed_model": self.embed_model,
            "message": "" if not missing else "Ollama 에 없는 모델: " + ", ".join(missing),
        }


def get_client():
    """설정(.env 의 PITCH_NOTE_AI_PROVIDER)에 맞는 AI 연결을 돌려줘요. 테스트에서는 가짜로 바꿔 끼워요."""
    if config.AI_PROVIDER == "ollama":
        return OllamaClient(config.OLLAMA_BASE, config.OLLAMA_CHAT_MODEL, config.OLLAMA_EMBED_MODEL,
                            config.AI_TIMEOUT_SEC)
    raise AIUnavailable(f"아직 지원하지 않는 AI 종류예요: {config.AI_PROVIDER}")
