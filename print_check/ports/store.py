"""存储契约：Web、CLI 和测试都只依赖这组方法。"""
from __future__ import annotations

from typing import Any, Protocol


class Store(Protocol):
    def save(self, kind: str, status: str, fields: dict[str, Any], result: dict[str, Any]) -> str: ...
    def get(self, record_id: str) -> dict[str, Any] | None: ...
    def list(self, kind: str, limit: int = 20) -> list[dict[str, Any]]: ...
    def update_review(
        self, record_id: str, expected_revision: int, fields: dict[str, Any], result: dict[str, Any],
    ) -> int: ...


class RevisionConflict(Exception):
    """复核说明基于旧版本保存；页面保留本次编辑并提示重新保存。"""

    def __init__(self, revision: int) -> None:
        super().__init__(f"当前版本为 {revision}，请刷新后再保存")
        self.revision = revision
