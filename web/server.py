"""FastAPI SaaS backend: curriculum, AST review, scaffold, cloud/local DB, streak/heatmap, billing, GitHub push."""

import base64
from datetime import date, timedelta
from email.message import EmailMessage
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import smtplib
import subprocess
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import BaseModel

from dsa_mentor.curriculum import LESSONS, PHASES, TOPICS, format_challenge
from dsa_mentor.reviewer import review_code
from dsa_mentor.scaffold import build_scaffold
from .db import SaaSDatabase

FREE_PHASES = {"phase1", "phase2"}
STATIC_DIR = Path(__file__).resolve().parent / "static"
LESSONS_BY_ID = {l.id: l for l in LESSONS}


class AuthRequest(BaseModel):
    email: str
    password: str


class ReviewRequest(BaseModel):
    lesson_id: str
    code: str


class ProgressSaveRequest(BaseModel):
    lesson_id: str
    code: str
    completed: bool = False


class RazorpayVerifyRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class GitHubConnectRequest(BaseModel):
    github_repo: str
    github_token: str = ""


class GitHubPushRequest(BaseModel):
    lesson_id: str
    code: str


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()


def _compute_streak(activity: Dict[str, int]) -> int:
    """Count consecutive days ending today (or yesterday) with >= 1 solve."""
    today = date.today()
    cur = today if activity.get(today.isoformat(), 0) > 0 else today - timedelta(days=1)
    streak = 0
    while activity.get(cur.isoformat(), 0) > 0:
        streak += 1
        cur -= timedelta(days=1)
    return streak


def _is_email_allowed(email: str) -> bool:
    """Return True if ALLOWED_EMAILS is unset or email is in the comma-separated allowlist."""
    raw = os.getenv("ALLOWED_EMAILS", "").strip()
    if not raw:
        return True
    allowed = {e.strip().lower() for e in raw.split(",") if e.strip()}
    return email.strip().lower() in allowed


def _sign_approval(email: str, action: str) -> str:
    secret = os.getenv("APPROVAL_SECRET", "dsa-mentor-approval-secret")
    msg = f"{action}:{email.strip().lower()}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _send_approval_email(user_email: str, approve_url: str, deny_url: str) -> None:
    """Send 1-click Approve/Deny email to ADMIN_EMAIL via Resend or Gmail SMTP."""
    admin = os.getenv("ADMIN_EMAIL", "").strip()
    if not admin:
        return
    subject = f"[Python + DSA Mentor] Login Approval Request: {user_email}"
    html = (
        f"<h3>New Login Request</h3>"
        f"<p><b>{user_email}</b> wants to access Python + DSA Mentor.</p>"
        f"<p><a href='{approve_url}' style='padding:10px 18px;background:#16a34a;color:#fff;"
        f"text-decoration:none;border-radius:6px;font-weight:bold;'>Approve User</a> &nbsp; "
        f"<a href='{deny_url}' style='padding:10px 18px;background:#dc2626;color:#fff;"
        f"text-decoration:none;border-radius:6px;font-weight:bold;'>Deny / Revoke</a></p>"
    )
    resend_key = os.getenv("RESEND_API_KEY", "").strip()
    if resend_key:
        try:
            httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {resend_key}"},
                json={"from": "onboarding@resend.dev", "to": [admin], "subject": subject, "html": html},
                timeout=10,
            )
            return
        except Exception:
            pass

    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    if smtp_user and smtp_pass:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = smtp_user
        msg["To"] = admin
        msg.set_content(f"{user_email} requested access.\nApprove: {approve_url}\nDeny: {deny_url}")
        msg.add_alternative(html, subtype="html")
        try:
            with smtplib.SMTP_SSL(os.getenv("SMTP_HOST", "smtp.gmail.com"), 465, timeout=10) as srv:
                srv.login(smtp_user, smtp_pass)
                srv.send_message(msg)
        except Exception:
            pass


def create_app(db_path: Optional[Path] = None, database_url: Optional[str] = None) -> FastAPI:
    """Create the FastAPI application backed by SQLite locally or PostgreSQL via DATABASE_URL."""
    db = SaaSDatabase(db_path=db_path, database_url=database_url)

    app = FastAPI(title="Python + DSA Mentor Web SaaS")
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def _get_user(authorization: Optional[str] = Header(default=None)) -> Optional[Dict[str, Any]]:
        if not authorization or not authorization.startswith("Bearer "):
            return None
        token = authorization.split(" ", 1)[1].strip()
        return db.fetchone(
            "SELECT u.* FROM sessions s JOIN users u ON s.user_id = u.id WHERE s.token = ?",
            (token,),
        )

    @app.get("/")
    def serve_index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/curriculum")
    def get_curriculum(user: Optional[Dict[str, Any]] = Depends(_get_user)) -> Dict[str, Any]:
        invite_only = bool(os.getenv("ALLOWED_EMAILS", "").strip() or os.getenv("ADMIN_EMAIL", "").strip())
        is_pro_user = bool(user and user["is_pro"])
        return {
            "phases": [{"id": p.id, "title": p.title, "weeks": p.weeks, "goal": p.goal} for p in PHASES],
            "topics": [{"id": t.id, "phase_id": t.phase_id, "title": t.title} for t in TOPICS if t.id != "t_custom"],
            "lessons": [
                {
                    "id": l.id,
                    "number": l.number,
                    "phase_id": l.phase_id,
                    "topic_id": l.topic_id,
                    "title": l.title,
                    "difficulty": l.difficulty,
                    "is_pro": l.phase_id not in FREE_PHASES,
                    "locked": (invite_only and user is None) or ((l.phase_id not in FREE_PHASES) and not is_pro_user),
                    "concept": l.concept.replace("`", ""),
                    "real_life": l.real_life.replace("`", ""),
                    "visual_dry_run": l.visual_dry_run.replace("`", ""),
                    "problem": format_challenge(l),
                    "starter_code": l.starter_code,
                    "hints": l.hints,
                    "solution": l.solution if ((not invite_only or user is not None) and (l.phase_id in FREE_PHASES or is_pro_user)) else "",
                    "test_cases": [
                        {"stdin": tc.stdin, "expected": tc.expected, "description": tc.description}
                        for tc in l.test_cases
                    ],
                }
                for l in LESSONS
            ],
        }

    @app.post("/api/review")
    def api_review(req: ReviewRequest) -> Dict[str, List[str]]:
        lesson = LESSONS_BY_ID.get(req.lesson_id)
        return {"notes": review_code(req.code, lesson)}

    @app.post("/api/scaffold")
    def api_scaffold(req: ReviewRequest) -> Dict[str, str]:
        lesson = LESSONS_BY_ID.get(req.lesson_id)
        if not lesson:
            raise HTTPException(status_code=404, detail="Lesson not found")
        return {"scaffold": build_scaffold(lesson)}

    def _base_url(request: Request) -> str:
        base = str(request.base_url).rstrip("/")
        if request.headers.get("x-forwarded-proto") == "https" and base.startswith("http://"):
            base = "https://" + base[len("http://"):]
        return base

    def _request_admin_approval(email: str, request: Request) -> None:
        from urllib.parse import urlencode
        base = _base_url(request)
        app_q = urlencode({"email": email, "sig": _sign_approval(email, "approve")})
        den_q = urlencode({"email": email, "sig": _sign_approval(email, "deny")})
        _send_approval_email(email, f"{base}/api/admin/approve?{app_q}", f"{base}/api/admin/deny?{den_q}")

    def _needs_approval(email: str, is_approved: int) -> bool:
        admin = os.getenv("ADMIN_EMAIL", "").strip().lower()
        if not admin:
            return False
        if email.strip().lower() == admin:
            return False
        return not bool(is_approved)

    @app.get("/api/admin/approve")
    def admin_approve(email: str, sig: str) -> HTMLResponse:
        em = email.strip().lower()
        if not hmac.compare_digest(sig, _sign_approval(em, "approve")):
            raise HTTPException(status_code=403, detail="Invalid approval signature.")
        db.execute("UPDATE users SET is_approved = 1 WHERE email = ?", (em,))
        return HTMLResponse(f"<h2>Approved!</h2><p><b>{em}</b> can now log in to Python + DSA Mentor.</p>")

    @app.get("/api/admin/deny")
    def admin_deny(email: str, sig: str) -> HTMLResponse:
        em = email.strip().lower()
        if not hmac.compare_digest(sig, _sign_approval(em, "deny")):
            raise HTTPException(status_code=403, detail="Invalid deny signature.")
        row = db.fetchone("SELECT id FROM users WHERE email = ?", (em,))
        if row:
            db.execute("UPDATE users SET is_approved = 0 WHERE id = ?", (row["id"],))
            db.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
        return HTMLResponse(f"<h2>Denied / Revoked</h2><p><b>{em}</b> cannot access Python + DSA Mentor.</p>")

    @app.post("/api/auth/register")
    def register(req: AuthRequest, request: Request) -> Dict[str, Any]:
        email = req.email.strip().lower()
        if "@" not in email or len(req.password) < 4:
            raise HTTPException(status_code=400, detail="Valid email and password (4+ chars) required.")
        if not _is_email_allowed(email):
            raise HTTPException(status_code=403, detail="Access Denied: This app is invite-only.")
        salt = secrets.token_hex(16)
        pw_hash = _hash_password(req.password, salt)
        token = secrets.token_urlsafe(24)
        uid = db.create_user_and_session(email, salt, pw_hash, token)
        if uid is None:
            raise HTTPException(status_code=409, detail="Account already exists. Please log in.")
        if _needs_approval(email, 0):
            db.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
            _request_admin_approval(email, request)
            raise HTTPException(
                status_code=403,
                detail="Pending Approval: An approval request has been sent to the owner's email.",
            )
        return {"token": token, "email": email, "is_pro": False}

    @app.post("/api/auth/login")
    def login(req: AuthRequest, request: Request) -> Dict[str, Any]:
        email = req.email.strip().lower()
        if not _is_email_allowed(email):
            raise HTTPException(status_code=403, detail="Access Denied: This app is invite-only.")
        row = db.fetchone("SELECT * FROM users WHERE email = ?", (email,))
        if not row or not hmac.compare_digest(_hash_password(req.password, row["salt"]), row["pw_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        if _needs_approval(email, row.get("is_approved", 0)):
            _request_admin_approval(email, request)
            raise HTTPException(
                status_code=403,
                detail="Pending Approval: An approval request has been sent to the owner's email.",
            )
        token = secrets.token_urlsafe(24)
        # Single-session lock: invalidate previous sessions on other devices
        db.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
        db.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, row["id"]))
        return {"token": token, "email": email, "is_pro": bool(row["is_pro"])}

    @app.post("/api/auth/logout")
    def logout(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
        if authorization and authorization.startswith("Bearer "):
            token = authorization.split(" ", 1)[1].strip()
            db.execute("DELETE FROM sessions WHERE token = ?", (token,))
        return {"ok": True}

    @app.get("/api/auth/config")
    def auth_config() -> Dict[str, Any]:
        return {
            "google_enabled": bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET")),
        }

    def _google_redirect_uri(request: Request) -> str:
        uri = str(request.url_for("google_callback"))
        if request.headers.get("x-forwarded-proto") == "https" and uri.startswith("http://"):
            uri = "https://" + uri[len("http://"):]
        return uri

    @app.get("/api/auth/google/login")
    def google_login(request: Request) -> RedirectResponse:
        client_id = os.getenv("GOOGLE_CLIENT_ID", "")
        if not client_id:
            raise HTTPException(status_code=400, detail="GOOGLE_CLIENT_ID not configured.")
        redirect_uri = _google_redirect_uri(request)
        from urllib.parse import urlencode
        params = urlencode({
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "online",
            "prompt": "select_account",
        })
        return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")

    @app.get("/api/auth/google/callback", name="google_callback")
    async def google_callback(code: str, request: Request) -> RedirectResponse:
        client_id = os.getenv("GOOGLE_CLIENT_ID", "")
        client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "")
        if not client_id or not client_secret:
            raise HTTPException(status_code=400, detail="Google OAuth not configured.")
        redirect_uri = _google_redirect_uri(request)
        async with httpx.AsyncClient(timeout=15) as client:
            tok_res = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            access_token = tok_res.json().get("access_token", "")
            if not access_token:
                return RedirectResponse("/?auth_error=Google+login+failed")
            user_res = await client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            email = user_res.json().get("email", "").strip().lower()
        if not email:
            return RedirectResponse("/?auth_error=No+email+from+Google")
        if not _is_email_allowed(email):
            return RedirectResponse("/?auth_error=Access+Denied:+Invite+Only")

        row = db.fetchone("SELECT * FROM users WHERE email = ?", (email,))
        token = secrets.token_urlsafe(24)
        is_pro = False
        if row:
            if _needs_approval(email, row.get("is_approved", 0)):
                _request_admin_approval(email, request)
                return RedirectResponse("/?auth_error=Pending+Approval:+Request+sent+to+owner+email")
            db.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
            db.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, row["id"]))
            is_pro = bool(row["is_pro"])
        else:
            uid = db.create_user_and_session(email, "google_oauth", secrets.token_hex(32), token)
            if _needs_approval(email, 0) and uid is not None:
                db.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
                _request_admin_approval(email, request)
                return RedirectResponse("/?auth_error=Pending+Approval:+Request+sent+to+owner+email")

        from urllib.parse import urlencode
        q = urlencode({"oauth_token": token, "oauth_email": email, "oauth_pro": "1" if is_pro else "0"})
        return RedirectResponse(f"/?{q}")

    @app.get("/api/progress")
    def get_progress(user: Optional[Dict[str, Any]] = Depends(_get_user)) -> Dict[str, Any]:
        if not user:
            raise HTTPException(status_code=401, detail="Not authenticated")
        activity = json.loads(user["activity_json"])
        today_key = date.today().isoformat()
        return {
            "email": user["email"],
            "is_pro": bool(user["is_pro"]),
            "completed_lessons": json.loads(user["completed_json"]),
            "saved_code": json.loads(user["saved_code_json"]),
            "activity": activity,
            "daily_goal": user["daily_goal"],
            "today_count": activity.get(today_key, 0),
            "streak": _compute_streak(activity),
            "github_repo": user["github_repo"],
            "github_connected": bool(user["github_repo"] and user["github_token"]),
        }

    @app.post("/api/progress/save")
    def save_progress(req: ProgressSaveRequest, user: Optional[Dict[str, Any]] = Depends(_get_user)) -> Dict[str, Any]:
        if not user:
            raise HTTPException(status_code=401, detail="Not authenticated")
        completed = set(json.loads(user["completed_json"]))
        activity = json.loads(user["activity_json"])
        newly_completed = req.completed and (req.lesson_id not in completed)
        if req.completed:
            completed.add(req.lesson_id)
        if newly_completed:
            today_key = date.today().isoformat()
            activity[today_key] = activity.get(today_key, 0) + 1

        saved_code = json.loads(user["saved_code_json"])
        saved_code[req.lesson_id] = req.code
        db.execute(
            "UPDATE users SET completed_json = ?, saved_code_json = ?, activity_json = ? WHERE id = ?",
            (json.dumps(sorted(completed)), json.dumps(saved_code), json.dumps(activity), user["id"]),
        )
        today_key = date.today().isoformat()
        return {
            "ok": True,
            "completed_count": len(completed),
            "today_count": activity.get(today_key, 0),
            "streak": _compute_streak(activity),
            "activity": activity,
        }

    # ---- Billing ----
    @app.get("/api/billing/config")
    def billing_config() -> Dict[str, Any]:
        rzp_key = os.getenv("RAZORPAY_KEY_ID", "")
        stripe_url = os.getenv("STRIPE_CHECKOUT_URL", "")
        return {
            "razorpay_key_id": rzp_key,
            "stripe_checkout_url": stripe_url,
            "demo_mode": not (rzp_key or stripe_url),
        }

    @app.post("/api/billing/verify-razorpay")
    def verify_razorpay(req: RazorpayVerifyRequest, user: Optional[Dict[str, Any]] = Depends(_get_user)) -> Dict[str, Any]:
        if not user:
            raise HTTPException(status_code=401, detail="Not authenticated")
        secret = os.getenv("RAZORPAY_KEY_SECRET", "")
        if not secret:
            raise HTTPException(status_code=400, detail="RAZORPAY_KEY_SECRET not configured on server.")
        msg = f"{req.razorpay_order_id}|{req.razorpay_payment_id}".encode("utf-8")
        expected = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, req.razorpay_signature):
            raise HTTPException(status_code=400, detail="Invalid Razorpay payment signature.")
        db.execute("UPDATE users SET is_pro = 1 WHERE id = ?", (user["id"],))
        return {"ok": True, "is_pro": True}

    @app.post("/api/upgrade")
    def upgrade_to_pro(user: Optional[Dict[str, Any]] = Depends(_get_user)) -> Dict[str, Any]:
        if not user:
            raise HTTPException(status_code=401, detail="Please sign in first to upgrade.")
        db.execute("UPDATE users SET is_pro = 1 WHERE id = ?", (user["id"],))
        return {"ok": True, "is_pro": True}

    # ---- GitHub Web Auto-Push ----
    def _local_gh_token() -> str:
        try:
            res = subprocess.run(
                ["gh", "auth", "token"],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if res.returncode == 0:
                return res.stdout.strip()
        except Exception:
            pass
        return ""

    @app.get("/api/github/config")
    def github_config() -> Dict[str, Any]:
        return {
            "oauth_enabled": bool(os.getenv("GITHUB_CLIENT_ID") and os.getenv("GITHUB_CLIENT_SECRET")),
            "local_gh_available": bool(_local_gh_token()),
            "db_backend": "postgres" if db.is_postgres else "sqlite",
        }

    @app.get("/api/github/oauth/login")
    def github_oauth_login(repo: str = "", token: str = "") -> RedirectResponse:
        client_id = os.getenv("GITHUB_CLIENT_ID", "")
        if not client_id:
            raise HTTPException(status_code=400, detail="GITHUB_CLIENT_ID not configured.")
        state = base64.urlsafe_b64encode(json.dumps({"repo": repo, "token": token}).encode()).decode()
        url = f"https://github.com/login/oauth/authorize?client_id={client_id}&scope=repo&state={state}"
        return RedirectResponse(url)

    @app.get("/api/github/oauth/callback")
    async def github_oauth_callback(code: str, state: str = "") -> RedirectResponse:
        client_id = os.getenv("GITHUB_CLIENT_ID", "")
        client_secret = os.getenv("GITHUB_CLIENT_SECRET", "")
        if not client_id or not client_secret:
            raise HTTPException(status_code=400, detail="GitHub OAuth not configured.")
        async with httpx.AsyncClient(timeout=15) as client:
            res = await client.post(
                "https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data={"client_id": client_id, "client_secret": client_secret, "code": code},
            )
            gh_tok = res.json().get("access_token", "")
        if gh_tok and state:
            try:
                info = json.loads(base64.urlsafe_b64decode(state.encode()).decode())
                sess_tok = info.get("token", "")
                repo = info.get("repo", "").strip().strip("/")
                row = db.fetchone("SELECT user_id FROM sessions WHERE token = ?", (sess_tok,))
                if row and "/" in repo:
                    db.execute(
                        "UPDATE users SET github_repo = ?, github_token = ? WHERE id = ?",
                        (repo, gh_tok, row["user_id"]),
                    )
            except Exception:
                pass
        return RedirectResponse("/")

    @app.post("/api/github/connect")
    def connect_github(req: GitHubConnectRequest, user: Optional[Dict[str, Any]] = Depends(_get_user)) -> Dict[str, Any]:
        if not user:
            raise HTTPException(status_code=401, detail="Please sign in first.")
        repo = req.github_repo.strip().strip("/")
        if "/" not in repo:
            raise HTTPException(status_code=400, detail="Enter repo as owner/repo (e.g. username/dsa-solutions).")
        tok = req.github_token.strip()
        if not tok:
            if not _local_gh_token():
                raise HTTPException(
                    status_code=400,
                    detail="No token provided and local gh CLI is not signed in. Paste a token or use GitHub OAuth.",
                )
            tok = "__local_gh__"
        db.execute(
            "UPDATE users SET github_repo = ?, github_token = ? WHERE id = ?",
            (repo, tok, user["id"]),
        )
        return {"ok": True, "github_repo": repo}

    @app.post("/api/github/push")
    async def push_to_github(req: GitHubPushRequest, user: Optional[Dict[str, Any]] = Depends(_get_user)) -> Dict[str, Any]:
        if not user:
            raise HTTPException(status_code=401, detail="Not authenticated")
        repo = user["github_repo"]
        token = _local_gh_token() if user["github_token"] == "__local_gh__" else user["github_token"]
        if not repo or not token:
            raise HTTPException(status_code=400, detail="Connect GitHub first.")
        lesson = LESSONS_BY_ID.get(req.lesson_id)
        if not lesson:
            raise HTTPException(status_code=404, detail="Lesson not found")

        slug = re.sub(r"[^a-zA-Z0-9]+", "_", lesson.title.lower()).strip("_")
        file_path = f"{lesson.phase_id}/{lesson.number:03d}_{slug}.py"
        api_url = f"https://api.github.com/repos/{repo}/contents/{file_path}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        }
        content_b64 = base64.b64encode((f'"""{lesson.title}"""\n\n' + req.code).encode("utf-8")).decode("ascii")

        async with httpx.AsyncClient(timeout=15) as client:
            existing = await client.get(api_url, headers=headers)
            sha = existing.json().get("sha") if existing.status_code == 200 else None
            payload: Dict[str, Any] = {
                "message": f"Solve {lesson.title}",
                "content": content_b64,
            }
            if sha:
                payload["sha"] = sha
            put_res = await client.put(api_url, headers=headers, json=payload)
            if put_res.status_code not in (200, 201):
                raise HTTPException(status_code=502, detail=f"GitHub API error: {put_res.text}")
        return {"ok": True, "path": file_path}

    return app


app = create_app()
