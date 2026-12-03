"""지식 서가: knowledge/*.md 문서를 조각내고(청크), 숫자로 바꿔(임베딩) 캐시에 얼려 두고, 질문과 비슷한 조각을 찾아요.

수업에서 배운 것과의 연결
- 14강 RAG: 자르기 → 임베딩 → 서가에 꽂기 → 비슷한 조각 찾기(코사인 유사도) → 답하기
- 15강 캐시: 임베딩은 시간이 걸려서 결과를 파일(.npy)로 얼려 두고 다시 꺼내 써요
- 16강 증분 갱신: 문서가 바뀌면 '바뀐 조각만' 다시 임베딩해요 (조각 내용의 지문(해시)으로 구분)

벡터 DB(Chroma 등) 대신 numpy 로 직접 계산해요. 문서가 수십 조각이라 이걸로 충분히 빨라요.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .llm import AIUnavailable

log = logging.getLogger(__name__)

CHUNK_SIZE = 600   # 한 조각 최대 글자 수
OVERLAP = 80       # 긴 절을 자를 때 앞 조각 끝을 이만큼 겹쳐요 (문장이 중간에 잘리는 것 방지)
TOP_K = 3          # 질문마다 근거로 쓸 조각 수


@dataclass
class Chunk:
    doc: str        # 문서 제목 (# 줄)
    section: str    # 절 제목 (## 줄)
    text: str       # 본문 (제목 포함)

    @property
    def key(self) -> str:
        """조각의 지문. 내용이 한 글자라도 바뀌면 지문이 달라져서 다시 임베딩해요."""
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()[:16]


def _split_long(text: str) -> list[str]:
    if len(text) <= CHUNK_SIZE:
        return [text]
    parts, start = [], 0
    while start < len(text):
        end = min(len(text), start + CHUNK_SIZE)
        parts.append(text[start:end])
        if end == len(text):
            break
        start = end - OVERLAP
    return parts


def load_chunks(folder: Path) -> list[Chunk]:
    """knowledge 폴더의 .md 파일을 '## 절' 단위로 잘라요. 절이 너무 길면 CHUNK_SIZE 로 한 번 더 잘라요."""
    chunks: list[Chunk] = []
    for path in sorted(folder.glob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        title = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), path.stem)
        section, body = "개요", []

        def flush():
            text = "\n".join(body).strip()
            if text:
                for piece in _split_long(f"[{title} > {section}]\n{text}"):
                    chunks.append(Chunk(title, section, piece))

        for ln in lines:
            if ln.startswith("# "):
                continue
            if ln.startswith("## "):
                flush()
                section, body = ln[3:].strip(), []
            else:
                body.append(ln)
        flush()
    return chunks


def _bigrams(text: str) -> set[str]:
    """두 글자씩 묶음. 한국어는 조사가 붙어서('보폭이', '보폭은') 낱말 그대로 비교하면 잘 안 맞아요."""
    s = re.sub(r"\s+", "", text.lower())
    return {s[i:i + 2] for i in range(len(s) - 1)}


class KnowledgeBase:
    def __init__(self, client, folder: Path, cache_dir: Path):
        self.client = client
        self.folder = folder
        self.cache_dir = cache_dir
        self.chunks: list[Chunk] = []
        self.vectors: np.ndarray | None = None    # 조각마다 한 줄 (길이 1 로 맞춘 벡터)
        self._lock = threading.Lock()

    # ---- 캐시 (15강 '반찬 냉동 보관') ----
    def _cache_paths(self) -> tuple[Path, Path]:
        safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", getattr(self.client, "embed_model", "model"))
        return self.cache_dir / f"knowledge_{safe}.json", self.cache_dir / f"knowledge_{safe}.npy"

    def _load_cache(self) -> dict[str, np.ndarray]:
        meta_path, vec_path = self._cache_paths()
        if not (meta_path.exists() and vec_path.exists()):
            return {}
        try:
            keys = json.loads(meta_path.read_text(encoding="utf-8"))["keys"]
            vecs = np.load(vec_path)
            return {k: vecs[i] for i, k in enumerate(keys) if i < len(vecs)}
        except (ValueError, KeyError, OSError):
            return {}   # 캐시가 깨졌으면 새로 만들어요

    def _save_cache(self) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        meta_path, vec_path = self._cache_paths()
        np.save(vec_path, self.vectors)
        meta_path.write_text(json.dumps({"keys": [c.key for c in self.chunks]}), encoding="utf-8")

    def ensure_index(self) -> int:
        """문서를 읽고, 캐시에 없는(새로 생기거나 바뀐) 조각만 임베딩해요. 새로 임베딩한 조각 수를 돌려줘요."""
        with self._lock:
            chunks = load_chunks(self.folder)
            if self.vectors is not None and [c.key for c in chunks] == [c.key for c in self.chunks]:
                return 0                                  # 그대로면 아무것도 안 해요
            cached = self._load_cache()
            todo = [c for c in chunks if c.key not in cached]
            if todo:
                new = self.client.embed([c.text for c in todo])
                for c, v in zip(todo, new):
                    cached[c.key] = np.asarray(v, dtype=np.float32)
            mat = np.stack([cached[c.key] for c in chunks]).astype(np.float32) if chunks else np.zeros((0, 1))
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            self.vectors = mat / np.where(norms == 0, 1, norms)
            self.chunks = chunks
            if todo:
                self._save_cache()
                log.info("AI 지식 문서 조각 %d개를 새로 임베딩했어요 (전체 %d개)", len(todo), len(chunks))
            return len(todo)

    def search(self, query: str, k: int = TOP_K, skip_doc_word: str | None = None) -> tuple[list[Chunk], str]:
        """질문과 비슷한 조각 k개. 두 번째 값은 찾은 방법: 'embedding'(뜻으로) 또는 'keyword'(글자로).

        skip_doc_word: 문서 제목에 이 낱말이 있으면 빼요. 투구 기록을 물을 때 '타격' 문서가 섞이지 않게 해요.
        임베딩 모델이 없거나 꺼져 있으면 글자 겹침으로라도 찾아요 (답하는 모델만 있어도 쓸 수 있게)."""
        def keep(c: Chunk) -> bool:
            return not (skip_doc_word and skip_doc_word in c.doc)

        try:
            self.ensure_index()
            q = np.asarray(self.client.embed([query])[0], dtype=np.float32)
            q = q / (np.linalg.norm(q) or 1)
            scores = self.vectors @ q                  # 코사인 유사도 (둘 다 길이 1 이라 내적 = 코사인)
            ranked = [self.chunks[i] for i in np.argsort(-scores)]
            return [c for c in ranked if keep(c)][:k], "embedding"
        except AIUnavailable as e:
            log.warning("임베딩을 못 써서 글자 겹침으로 찾아요: %s", e)
            chunks = self.chunks or load_chunks(self.folder)
            qb = _bigrams(query)
            scored = sorted(chunks, key=lambda c: len(qb & _bigrams(c.text)), reverse=True)
            return [c for c in scored if keep(c)][:k], "keyword"


_kb: KnowledgeBase | None = None
_kb_lock = threading.Lock()


def get_knowledge_base(client, folder: Path, cache_dir: Path) -> KnowledgeBase:
    """서버 안에서 하나만 만들어 같이 써요 (매 질문마다 문서를 다시 읽지 않게).
    임베딩 모델이 바뀌면 새로 만들어요."""
    global _kb
    with _kb_lock:
        if (_kb is None or _kb.folder != folder or _kb.cache_dir != cache_dir
                or getattr(_kb.client, "embed_model", None) != getattr(client, "embed_model", None)):
            _kb = KnowledgeBase(client, folder, cache_dir)
        else:
            _kb.client = client
        return _kb


def reset() -> None:
    """테스트용: 만들어 둔 서가를 버려요."""
    global _kb
    with _kb_lock:
        _kb = None
