import secrets

import cv2
import numpy as np
from fastapi.testclient import TestClient

from app.main import app


def new_client() -> TestClient:
    return TestClient(app)


def signup(client: TestClient, nickname: str = "투수") -> dict:
    username = f"u{secrets.token_hex(4)}"
    r = client.post("/api/auth/signup",
                    json={"username": username, "nickname": nickname, "password": "password123"})
    assert r.status_code == 201, r.text
    return {**r.json(), "username": username}


def make_video(path) -> None:
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 60, (1500, 1000))
    for i in range(90):
        out.write(np.full((1000, 1500, 3), 60 + i, dtype=np.uint8))
    out.release()


def upload(client: TestClient, path, **form):
    with open(path, "rb") as f:
        return client.post("/api/analyses", files={"video": ("pitch.mp4", f, "video/mp4")},
                           data={"hand": "R", "pitch_type": "직구", **form})
