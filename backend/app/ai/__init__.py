"""AI 코치 도우미 (수업 13~16강의 RAG 챗봇을 야구 노트에 맞춘 것).

파일 나누기 (16강 '자동차 부품'과 같은 구성)
- llm.py        엔진 연결: Ollama 에 질문 보내기(chat), 문장을 숫자로 바꾸기(embed)
- knowledge.py  지식 서가: knowledge/*.md 를 조각내고, 임베딩해서 캐시에 얼리고, 비슷한 조각 찾기
- coach.py      코치 도우미 규칙: 시스템 프롬프트, 기록 요약, 통증 단어 안전 안내(코드가 찾아요)
- routers/ai.py 웹 API 창구: /api/ai/status, /api/ai/chat
"""
