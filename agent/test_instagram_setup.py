import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.approvals import PublishError
from agent.instagram_setup import ig_setup, refresh_token

TOKEN = "OLD-SECRET-TOKEN"


class R:
    def __init__(self, status=200, data=None, text=None):
        import json
        self.status_code, self._d = status, data or {}
        self.text = text if text is not None else json.dumps(self._d)

    def json(self):
        return self._d


class S:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def get(self, url, **kw):
        self.calls.append((url, kw))
        if isinstance(self.resp, Exception):
            raise self.resp
        return self.resp


@pytest.fixture
def envfile(tmp_path, monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", TOKEN)
    monkeypatch.delenv("IG_USER_ID", raising=False)
    p = tmp_path / ".env"
    p.write_text(f"ANTHROPIC_API_KEY=k\nIG_ACCESS_TOKEN={TOKEN}\n", encoding="utf-8")
    return p


def test_setup_saves_user_id(envfile):
    r = ig_setup(S(R(data={"user_id": "1789", "username": "ali"})), envfile)
    assert r == {"username": "ali", "user_id": "1789", "env_updated": True}
    assert "IG_USER_ID=1789" in envfile.read_text(encoding="utf-8")


def test_setup_bad_token_is_redacted(envfile):
    with pytest.raises(PublishError) as e:
        ig_setup(S(R(status=401, text=f"invalid {TOKEN}")), envfile)
    assert TOKEN not in str(e.value)
    with pytest.raises(PublishError) as e:
        ig_setup(S(requests.ConnectionError(f"x {TOKEN}")), envfile)
    assert TOKEN not in str(e.value)


def test_setup_without_token(monkeypatch, tmp_path):
    monkeypatch.delenv("IG_ACCESS_TOKEN", raising=False)
    with pytest.raises(PublishError):
        ig_setup(S(R()), tmp_path / ".env")


def test_refresh_updates_env_without_leaking(envfile):
    s = S(R(data={"access_token": "NEW-TOKEN", "expires_in": 5183944}))
    r = refresh_token(s, envfile)
    assert r == {"expires_days": 59} and "NEW-TOKEN" not in str(r)
    txt = envfile.read_text(encoding="utf-8")
    assert "IG_ACCESS_TOKEN=NEW-TOKEN" in txt and TOKEN not in txt and "ANTHROPIC_API_KEY=k" in txt
    assert s.calls[0][1]["params"]["grant_type"] == "ig_refresh_token"


def test_refresh_requires_env_file_before_calling_api(tmp_path, monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", TOKEN)
    s = S(R())
    with pytest.raises(PublishError):
        refresh_token(s, tmp_path / "missing.env")
    assert not s.calls
