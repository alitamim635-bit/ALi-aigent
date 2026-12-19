#!/usr/bin/env python3
"""دستیار شخصی: مرتب‌کردن یادداشت‌ها و مدیریت محتوا (با تأیید انسانی)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from agent.approvals import ApprovalQueue, FilePublisher
from agent.content import draft_from_ideas
from agent.llm import LazyClient, LLMError
from agent.notes import organize_notes
from agent.state import State

ROOT = Path(__file__).resolve().parent


def load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def paths():
    return (
        Path(os.getenv("NOTES_DIR", ROOT / "notes" / "inbox")),
        Path(os.getenv("OUTPUT_DIR", ROOT / "output")),
        Path(os.getenv("STATE_DIR", ROOT / "state")),
    )


def cmd_organize(client, state, out_dir, notes_dir) -> int:
    r = organize_notes(client, notes_dir, out_dir, state)
    if not r["digest"] and not r["errors"]:
        print("یادداشت جدیدی برای پردازش نبود.")
    if r["digest"]:
        print(f"✅ {r['processed']} یادداشت مرتب شد: {r['digest']}")
    for e in r["errors"]:
        print(f"❌ {e}")
    return 1 if r["errors"] else 0


def cmd_ideas(client, state, queue, platform) -> int:
    r = draft_from_ideas(client, state, queue, platform)
    print(f"✅ {len(r['created'])} پیش‌نویس به صف تأیید رفت." if r["created"] else "ایدهٔ جدیدی نبود.")
    for e in r["errors"]:
        print(f"❌ {e}")
    return 1 if r["errors"] else 0


def main(argv=None) -> int:
    load_env()
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("organize", help="مرتب‌کردن یادداشت‌های جدید")
    pi = sub.add_parser("ideas", help="ساخت پیش‌نویس از ایده‌ها و ورود به صف تأیید")
    pi.add_argument("--platform", default="instagram", choices=["instagram", "youtube"])
    sub.add_parser("queue", help="نمایش صف تأیید")
    for name in ("show", "approve", "reject"):
        sub.add_parser(name).add_argument("id")
    sub.add_parser("publish", help="خروجی‌گرفتن از موارد تأییدشده")
    sub.add_parser("daily", help="organize + ideas (هرگز منتشر نمی‌کند)")
    a = p.parse_args(argv)

    notes_dir, out_dir, state_dir = paths()
    state, queue, client = State(state_dir), ApprovalQueue(state_dir), LazyClient()
    try:
        if a.cmd == "organize":
            return cmd_organize(client, state, out_dir, notes_dir)
        if a.cmd == "ideas":
            return cmd_ideas(client, state, queue, a.platform)
        if a.cmd == "daily":
            return max(cmd_organize(client, state, out_dir, notes_dir), cmd_ideas(client, state, queue, "instagram"))
        if a.cmd == "queue":
            items = queue.list()
            for i in items:
                print(f"[{i['id']}] {i['status']:9} {i['platform']:9} {i['payload']['title']}")
            if not items:
                print("صف خالی است.")
            return 0
        if a.cmd == "show":
            i = queue.get(a.id)
            pl = i["payload"]
            print(f"{pl['title']}\n\n{pl['hook']}\n\n{pl['body']}\n\n{pl['cta']}\n{' '.join(pl['hashtags'])}\n\nوضعیت: {i['status']}")
            return 0
        if a.cmd in ("approve", "reject"):
            getattr(queue, a.cmd)(a.id)
            state.log(a.cmd, "ok", queue_id=a.id)
            print("انجام شد.")
            return 0
        if a.cmd == "publish":
            done = queue.publish_approved(FilePublisher(out_dir))
            state.log("publish", "ok", ids=done)
            print(f"✅ {len(done)} مورد در output/ready_to_post ذخیره شد." if done else "مورد تأییدشده‌ای نبود.")
            return 0
    except (KeyError, ValueError) as e:
        print(f"❌ {e}")
        return 1
    except LLMError as e:
        print(f"❌ {e}")
        state.log(a.cmd, "error", error=str(e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
