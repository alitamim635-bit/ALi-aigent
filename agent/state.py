"""وضعیت اجرا: جلوگیری از پردازش تکراری، صف ایده‌ها و گزارش اجراها."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


class State:
    def __init__(self, state_dir):
        self.dir = Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.run_id = uuid.uuid4().hex[:8]  # شناسهٔ همین اجرا برای ردیابی
        self._processed_path = self.dir / "processed.json"
        self._ideas_path = self.dir / "ideas.json"
        self._log_path = self.dir / "runs.jsonl"
        self.processed: dict = read_json(self._processed_path, {})
        self.ideas: list = read_json(self._ideas_path, [])

    # --- یادداشت‌های پردازش‌شده (با هش محتوا) ---
    def is_processed(self, key: str) -> bool:
        return key in self.processed

    def mark_processed(self, key: str, info: dict) -> None:
        self.processed[key] = info
        write_json(self._processed_path, self.processed)

    # --- ایده‌های محتوا ---
    def add_ideas(self, texts: list[str], source: str) -> int:
        known = {i["id"] for i in self.ideas}
        added = 0
        for t in texts:
            iid = sha(t)[:10]
            if iid in known:
                continue
            self.ideas.append({"id": iid, "text": t, "source": source, "status": "new"})
            known.add(iid)
            added += 1
        if added:
            write_json(self._ideas_path, self.ideas)
        return added

    def new_ideas(self) -> list[dict]:
        return [i for i in self.ideas if i["status"] == "new"]

    def mark_ideas(self, ids: list[str], status: str) -> None:
        for i in self.ideas:
            if i["id"] in ids:
                i["status"] = status
        write_json(self._ideas_path, self.ideas)

    # --- گزارش اجرا ---
    def log(self, task: str, status: str, **extra) -> None:
        row = {
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "run_id": self.run_id,
            "task": task,
            "status": status,
            **extra,
        }
        with self._log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
