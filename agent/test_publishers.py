import json
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.approvals import ApprovalQueue, PublishError
from agent.publishers import InstagramPublisher, RoutingPublisher, YouTubePublisher

DRAFT = {"title": "عنوان", "hook": "قلاب", "body": "متن اصلی", "hashtags": ["a", "#b"], "cta": "دعوت"}
TOKEN = "SECRET-TOKEN-123"


class R:
    def __init__(self, status=200, data=None, headers=None, text=None):
        self.status_code, self._d, self.headers = status, data or {}, headers or {}
        self.text = text if text is not None else json.dumps(self._d)

    def json(self):
        return self._d


class S:
    def __init__(self, script):
        self.script, self.calls = list(script), []

    def _go(self, method, url, **kw):
        self.calls.append((method, url, kw))
        r = self.script.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def post(self, url, **kw): return self._go("post", url, **kw)
    def get(self, url, **kw): return self._go("get", url, **kw)
    def put(self, url, **kw): return self._go("put", url, **kw)


@pytest.fixture
def video(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x" * 1234)
    return v


def approved(video):
    return {"id": "i1", "platform": "instagram", "payload": DRAFT, "status": "approved",
            "approved_at": "t", "media": str(video)}


@pytest.fixture(autouse=True)
def env(monkeypatch):
    for k, v in {"IG_ACCESS_TOKEN": TOKEN, "IG_USER_ID": "42", "YT_CLIENT_ID": "cid",
                 "YT_CLIENT_SECRET": "csecret", "YT_REFRESH_TOKEN": "rtok"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("YT_PRIVACY", raising=False)


IG_OK = [R(data={"id": "C1", "uri": "https://rupload.facebook.com/ig-api-upload/C1"}), R(data={"success": True}),
         R(data={"status_code": "IN_PROGRESS"}), R(data={"status_code": "FINISHED"}),
         R(data={"id": "M1"}), R(data={"permalink": "https://instagram.com/reel/x"})]


def test_instagram_happy_path(video):
    s = S(IG_OK)
    res = InstagramPublisher(session=s, sleep=lambda _: None).publish(approved(video))
    assert res["id"] == "M1" and res["url"].endswith("/reel/x")
    create = s.calls[0][2]["json"]
    assert create["media_type"] == "REELS" and create["upload_type"] == "resumable"
    assert "#a #b" in create["caption"] and "قلاب" in create["caption"]
    up = s.calls[1][2]["headers"]
    assert up["offset"] == "0" and up["file_size"] == "1234"
    assert s.calls[4][1].endswith("/42/media_publish")


def test_instagram_processing_error_never_publishes(video):
    s = S(IG_OK[:2] + [R(data={"status_code": "ERROR"})])
    with pytest.raises(PublishError) as e:
        InstagramPublisher(session=s, sleep=lambda _: None).publish(approved(video))
    assert not e.value.maybe_published and len(s.calls) == 3


def test_instagram_publish_5xx_and_network_are_ambiguous(video):
    for last in (R(status=500, text="boom"), requests.ConnectionError(f"fail {TOKEN}")):
        s = S(IG_OK[:4] + [last])
        with pytest.raises(PublishError) as e:
            InstagramPublisher(session=s, sleep=lambda _: None).publish(approved(video))
        assert e.value.maybe_published and TOKEN not in str(e.value)


def test_instagram_4xx_is_definite_and_token_redacted(video):
    s = S([R(status=400, text=f"bad token {TOKEN}")])
    with pytest.raises(PublishError) as e:
        InstagramPublisher(session=s).publish(approved(video))
    assert not e.value.maybe_published and TOKEN not in str(e.value)


def test_publishers_refuse_unapproved_and_bad_media(video, tmp_path):
    item = approved(video) | {"status": "pending"}
    with pytest.raises(PermissionError):
        InstagramPublisher(session=S([])).publish(item)
    with pytest.raises(PermissionError):
        YouTubePublisher(session=S([])).publish(item)
    txt = tmp_path / "a.txt"
    txt.write_text("x")
    with pytest.raises(PublishError):
        InstagramPublisher(session=S([])).publish(approved(txt))


def test_instagram_caption_too_long(video):
    item = approved(video) | {"payload": DRAFT | {"body": "ی" * 2300}}
    with pytest.raises(PublishError):
        InstagramPublisher(session=S([])).publish(item)


def test_missing_credentials(monkeypatch):
    monkeypatch.delenv("IG_ACCESS_TOKEN")
    with pytest.raises(PublishError):
        InstagramPublisher()


def test_youtube_happy_path_defaults_private(video):
    s = S([R(data={"access_token": "AT"}), R(headers={"Location": "https://up/loc"}), R(data={"id": "V1"})])
    res = YouTubePublisher(session=s).publish(approved(video) | {"platform": "youtube"})
    assert res == {"platform": "youtube", "id": "V1", "url": "https://youtu.be/V1", "privacy": "private"}
    body = s.calls[1][2]["json"]
    assert body["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
    assert body["snippet"]["title"] == "عنوان" and s.calls[1][2]["headers"]["X-Upload-Content-Length"] == "1234"
    assert s.calls[2][0] == "put"


def test_youtube_upload_drop_is_ambiguous(video):
    s = S([R(data={"access_token": "AT"}), R(headers={"Location": "https://up/loc"}), requests.ConnectionError("x")])
    with pytest.raises(PublishError) as e:
        YouTubePublisher(session=s).publish(approved(video))
    assert e.value.maybe_published


def test_youtube_bad_privacy(monkeypatch):
    monkeypatch.setenv("YT_PRIVACY", "everyone")
    with pytest.raises(PublishError):
        YouTubePublisher(session=S([]))


class Stub:
    def __init__(self, exc=None):
        self.exc, self.n = exc, 0

    def requires_media(self, item): return True

    def publish(self, item):
        self.n += 1
        if self.exc:
            raise self.exc
        return {"id": "Z", "url": "https://x"}


def queue_with_approved(tmp_path, video=None):
    q = ApprovalQueue(tmp_path / "s")
    it = q.add("post", "instagram", DRAFT, key="k")
    q.approve(it["id"])
    if video:
        q.attach_media(it["id"], video)
    return q, it["id"]


def test_queue_skips_without_media_and_dry_run(tmp_path, video):
    q, iid = queue_with_approved(tmp_path)
    stub = Stub()
    assert q.publish_approved(stub)["skipped"][0][0] == iid and stub.n == 0
    q.attach_media(iid, video)
    assert q.publish_approved(stub, dry_run=True)["would_publish"] == [iid] and stub.n == 0


def test_queue_success_is_idempotent(tmp_path, video):
    q, iid = queue_with_approved(tmp_path, video)
    stub = Stub()
    assert q.publish_approved(stub)["published"] == [iid]
    assert q.publish_approved(stub)["published"] == [] and stub.n == 1
    assert ApprovalQueue(tmp_path / "s").get(iid)["result"]["id"] == "Z"  # ذخیره‌شده روی دیسک


def test_queue_failure_vs_unknown(tmp_path, video):
    q, iid = queue_with_approved(tmp_path, video)
    assert q.publish_approved(Stub(PublishError("بد")))["failed"][0][0] == iid
    assert q.get(iid)["status"] == "failed"
    q.retry(iid)
    rep = q.publish_approved(Stub(PublishError("نامعلوم", maybe_published=True)))
    assert rep["unknown"] and q.get(iid)["status"] == "publishing"
    assert q.publish_approved(Stub())["published"] == []  # تا بررسی دستی دوباره منتشر نمی‌شود
    q.retry(iid)
    assert q.publish_approved(Stub())["published"] == [iid]


def test_router_default_is_file_mode(tmp_path, video):
    q, iid = queue_with_approved(tmp_path)
    rep = q.publish_approved(RoutingPublisher(tmp_path / "o", live=False))
    assert rep["published"] == [iid] and (tmp_path / "o" / "ready_to_post").exists()
