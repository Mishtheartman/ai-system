"""JSON-file persistence plus an append-only JSONL audit log.

Storage choice: plain JSON files keep the prototype dependency-free and inspectable. The audit log
is only ever opened in append mode; nothing in the package rewrites or deletes it.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from casta.models import Document, Entry


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, data_dir: str | os.PathLike[str]):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._docs_path = self.dir / "documents.json"
        self._entries_path = self.dir / "entries.json"
        self._acl_path = self.dir / "matters.json"
        self._audit_path = self.dir / "audit.jsonl"
        self.documents: dict[str, Document] = {
            k: Document.from_dict(v) for k, v in self._load(self._docs_path).items()
        }
        self.entries: dict[str, Entry] = {
            k: Entry.from_dict(v) for k, v in self._load(self._entries_path).items()
        }
        self.acl: dict[str, list[str]] = self._load(self._acl_path)

    # -- persistence -------------------------------------------------------------------------
    @staticmethod
    def _load(path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _write(path: Path, data: dict[str, Any]) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)

    def save(self) -> None:
        self._write(self._docs_path, {k: v.to_dict() for k, v in self.documents.items()})
        self._write(self._entries_path, {k: v.to_dict() for k, v in self.entries.items()})
        self._write(self._acl_path, self.acl)

    # -- ids ---------------------------------------------------------------------------------
    def next_doc_id(self) -> str:
        return f"D-{len(self.documents) + 1:04d}"

    def next_entry_id(self) -> str:
        return f"E-{len(self.entries) + 1:04d}"

    # -- access control ----------------------------------------------------------------------
    def authorize(self, matter_id: str, user_id: str) -> None:
        users = self.acl.setdefault(matter_id, [])
        if user_id not in users:
            users.append(user_id)
        self.save()

    def is_authorized(self, matter_id: str, user_id: str) -> bool:
        return user_id in self.acl.get(matter_id, [])

    # -- audit log (append-only) -------------------------------------------------------------
    def audit(self, user_id: str, action: str, matter_id: str | None, **details: Any) -> None:
        record = {
            "ts": utcnow(),
            "user_id": user_id,
            "action": action,
            "matter_id": matter_id,
            "details": details,
        }
        with open(self._audit_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")

    def read_audit(self, matter_id: str | None = None) -> list[dict[str, Any]]:
        if not self._audit_path.exists():
            return []
        rows = [json.loads(line) for line in self._audit_path.read_text(encoding="utf-8").splitlines() if line]
        if matter_id is not None:
            rows = [r for r in rows if r["matter_id"] == matter_id]
        return rows

    def matter_entries(self, matter_id: str) -> list[Entry]:
        return [e for e in self.entries.values() if e.matter_id == matter_id]
