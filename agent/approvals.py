"""صف تأیید انسانی. هیچ چیزی بدون تأیید صریح منتشر نمی‌شود."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .state import read_json, sha, write_json


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ApprovalQueue:
    def __init__(self, state_dir):
        self.path = Path(state_dir) / "queue.json"
        Path(state_dir).mkdir(parents=True, exist_ok=True)
        self.items: list[dict] = read_json(self.path, [])

    def _save(self):
        write_json(self.path, self.items)

    def add(self, kind: str, platform: str, payload: dict, key: str):
        iid = sha(key)[:8]
        if any(i["id"] == iid for i in self.items):
            return None  # تکراری
        item = {"id": iid, "kind": kind, "platform": platform, "payload": payload,
                "status": "pending", "created": _now()}
        self.items.append(item)
        self._save()
        return item

    def get(self, iid: str) -> dict:
        for i in self.items:
            if i["id"] == iid:
                return i
        raise KeyError(f"مورد {iid} پیدا نشد.")

    def list(self, status: str | None = None) -> list[dict]:
        return [i for i in self.items if status in (None, i["status"])]

    def _move(self, iid: str, new: str, allowed_from: str) -> dict:
        item = self.get(iid)
        if item["status"] != allowed_from:
            raise ValueError(f"وضعیت فعلی «{item['status']}» است؛ فقط از «{allowed_from}» ممکن است.")
        item["status"] = new
        item[f"{new}_at"] = _now()
        self._save()
        return item

    def approve(self, iid: str) -> dict:
        return self._move(iid, "approved", "pending")

    def reject(self, iid: str) -> dict:
        return self._move(iid, "rejected", "pending")

    def publish_approved(self, publisher) -> list[str]:
        done = []
        for item in self.list("approved"):
            publisher.publish(item)
            item["status"] = "published"
            item["published_at"] = _now()
            done.append(item["id"])
        if done:
            self._save()
        return done


class FilePublisher:
    """پیش‌فرض ایمن: متن تأییدشده را در پوشهٔ ready_to_post می‌نویسد تا خودت منتشر کنی.
    برای انتشار خودکار، کلاسی با همین متد publish بنویس و فقط کمترین دسترسی API را بده."""

    def __init__(self, output_dir):
        self.dir = Path(output_dir) / "ready_to_post"

    def publish(self, item: dict) -> Path:
        if item["status"] != "approved":
            raise PermissionError("انتشار بدون تأیید مجاز نیست.")
        self.dir.mkdir(parents=True, exist_ok=True)
        p = item["payload"]
        tags = " ".join(p.get("hashtags", []))
        body = f"# {p['title']}\n\nپلتفرم: {item['platform']}\n\n**قلاب:** {p['hook']}\n\n{p['body']}\n\n{p.get('cta', '')}\n\n{tags}\n"
        path = self.dir / f"{item['platform']}-{item['id']}.md"
        path.write_text(body, encoding="utf-8")
        return path
