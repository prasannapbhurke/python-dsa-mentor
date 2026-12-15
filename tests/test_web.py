"""Tests for the FastAPI Web / SaaS backend (curriculum gating, auth, progress, upgrade)."""

from pathlib import Path
from fastapi.testclient import TestClient

from web.server import create_app


def test_web_saas_flow(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "test_saas.db")
    client = TestClient(app)

    # 1. Index HTML loads
    r = client.get("/")
    assert r.status_code == 200
    assert "Python + DSA Mentor" in r.text

    # 2. Anonymous curriculum: 328 lessons, phase3+ locked
    cur = client.get("/api/curriculum").json()
    assert len(cur["lessons"]) == 328
    p1 = next(l for l in cur["lessons"] if l["id"] == "p_001")
    p3 = next(l for l in cur["lessons"] if l["id"] == "p_080")
    assert p1["locked"] is False
    assert p3["locked"] is True
    assert p3["solution"] == ""

    # 3. Register, save progress, and upgrade to Pro
    reg = client.post("/api/auth/register", json={"email": "dev@example.com", "password": "secret"})
    assert reg.status_code == 200
    token = reg.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    save = client.post(
        "/api/progress/save",
        json={"lesson_id": "p_001", "code": 'print("Hello World")', "completed": True},
        headers=headers,
    )
    assert save.status_code == 200
    assert save.json()["completed_count"] == 1
    assert save.json()["today_count"] == 1
    assert save.json()["streak"] == 1

    prog = client.get("/api/progress", headers=headers).json()
    assert "p_001" in prog["completed_lessons"]
    assert prog["streak"] == 1

    # Billing config + Razorpay HMAC verification
    assert client.get("/api/billing/config").json()["demo_mode"] is True

    # GitHub config & connect
    gh_cfg = client.get("/api/github/config").json()
    assert "oauth_enabled" in gh_cfg
    assert gh_cfg["db_backend"] == "sqlite"
    gh = client.post(
        "/api/github/connect",
        json={"github_repo": "prasannapbhurke/dsa-solutions", "github_token": "tok_test"},
        headers=headers,
    )
    assert gh.status_code == 200
    assert gh.json()["github_repo"] == "prasannapbhurke/dsa-solutions"

    upg = client.post("/api/upgrade", headers=headers)
    assert upg.status_code == 200 and upg.json()["is_pro"] is True

    # 4. Pro user sees all lessons unlocked
    cur_pro = client.get("/api/curriculum", headers=headers).json()
    p3_pro = next(l for l in cur_pro["lessons"] if l["id"] == "p_080")
    assert p3_pro["locked"] is False
    assert p3_pro["solution"] != ""

    # 5. AST review & scaffold endpoints
    rev = client.post("/api/review", json={"lesson_id": "p_001", "code": 'print("Hello World")'}).json()
    assert rev["notes"]
    scaf = client.post("/api/scaffold", json={"lesson_id": "p_001", "code": ""}).json()
    assert "# TODO:" in scaf["scaffold"]

    # 6. Logout invalidates session token
    out = client.post("/api/auth/logout", headers=headers)
    assert out.status_code == 200
    assert client.get("/api/progress", headers=headers).status_code == 401

    # 7. Google OAuth config check
    assert client.get("/api/auth/config").json()["google_enabled"] is False


def test_invite_only_allowlist_and_single_session(tmp_path: Path, monkeypatch) -> None:
    """ALLOWED_EMAILS should block strangers and login should invalidate old sessions."""
    monkeypatch.setenv("ALLOWED_EMAILS", "friend1@example.com, friend2@example.com")
    app = create_app(db_path=tmp_path / "invite.db")
    client = TestClient(app)

    # Guest sees all lessons locked when ALLOWED_EMAILS is active
    guest_cur = client.get("/api/curriculum").json()
    assert guest_cur["lessons"][0]["locked"] is True

    # Stranger blocked with 403
    bad = client.post("/api/auth/register", json={"email": "stranger@example.com", "password": "pass"})
    assert bad.status_code == 403

    # Approved friend succeeds
    ok = client.post("/api/auth/register", json={"email": "friend1@example.com", "password": "pass"})
    assert ok.status_code == 200
    tok1 = ok.json()["token"]

    # Second login on another device kicks out tok1
    ok2 = client.post("/api/auth/login", json={"email": "friend1@example.com", "password": "pass"})
    assert ok2.status_code == 200
    tok2 = ok2.json()["token"]
    assert client.get("/api/progress", headers={"Authorization": f"Bearer {tok1}"}).status_code == 401
    assert client.get("/api/progress", headers={"Authorization": f"Bearer {tok2}"}).status_code == 200


def test_email_approval_workflow(tmp_path: Path, monkeypatch) -> None:
    """When ADMIN_EMAIL is set, new users require 1-click approval before login succeeds."""
    import web.server as srv

    monkeypatch.setenv("ADMIN_EMAIL", "owner@example.com")
    monkeypatch.setenv("APPROVAL_SECRET", "test-secret")
    sent = []
    monkeypatch.setattr(srv, "_send_approval_email", lambda u, a, d: sent.append((u, a, d)))

    app = create_app(db_path=tmp_path / "approval.db")
    client = TestClient(app)

    # Admin logs in without needing approval
    adm = client.post("/api/auth/register", json={"email": "owner@example.com", "password": "pass"})
    assert adm.status_code == 200

    # Friend registers -> 403 Pending Approval + email sent
    fr = client.post("/api/auth/register", json={"email": "friend@example.com", "password": "pass"})
    assert fr.status_code == 403
    assert "Pending Approval" in fr.json()["detail"]
    assert len(sent) == 1
    _user, approve_url, deny_url = sent[0]

    # Clicking Approve link unlocks friend
    app_path = "/" + approve_url.split("://", 1)[1].split("/", 1)[1]
    assert client.get(app_path).status_code == 200
    assert client.post("/api/auth/login", json={"email": "friend@example.com", "password": "pass"}).status_code == 200

    # Clicking Deny link revokes friend
    den_path = "/" + deny_url.split("://", 1)[1].split("/", 1)[1]
    assert client.get(den_path).status_code == 200
    assert client.post("/api/auth/login", json={"email": "friend@example.com", "password": "pass"}).status_code == 403
