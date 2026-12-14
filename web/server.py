"""FastAPI SaaS backend: curriculum, AST review, scaffold, SQLite auth, streak/heatmap, billing, GitHub push."""

import base64
from datetime import date, timedelta
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import BaseModel

from dsa_mentor.curriculum import LESSONS, PHASES, TOPICS, format_challenge
from dsa_mentor.reviewer import review_code
from dsa_mentor.scaffold import build_scaffold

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
    github_repo: str  # format: owner/repo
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


def _init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                salt TEXT NOT NULL,
                pw_hash TEXT NOT NULL,
                is_pro INTEGER NOT NULL DEFAULT 0,
                completed_json TEXT NOT NULL DEFAULT '[]',
                saved_code_json TEXT NOT NULL DEFAULT '{}',
                activity_json TEXT NOT NULL DEFAULT '{}',
                daily_goal INTEGER NOT NULL DEFAULT 3,
                github_repo TEXT NOT NULL DEFAULT '',
                github_token TEXT NOT NULL DEFAULT ''
            )
            """
        )
        # Safe migrations for existing DBs
        cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "activity_json" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN activity_json TEXT NOT NULL DEFAULT '{}'")
        if "daily_goal" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN daily_goal INTEGER NOT NULL DEFAULT 3")
        if "github_repo" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN github_repo TEXT NOT NULL DEFAULT ''")
        if "github_token" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN github_token TEXT NOT NULL DEFAULT ''")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
            """
        )


def create_app(db_path: Optional[Path] = None) -> FastAPI:
    """Create the FastAPI application with an optional custom SQLite DB path."""
    if db_path is None:
        if os.getenv("VERCEL"):
            db_path = Path("/tmp/web_saas.db")
        else:
            db_path = Path(__file__).resolve().parent.parent / "data" / "web_saas.db"
    _init_db(db_path)

    app = FastAPI(title="Python + DSA Mentor Web SaaS")
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def _get_user(authorization: Optional[str] = Header(default=None)) -> Optional[Dict[str, Any]]:
        if not authorization or not authorization.startswith("Bearer "):
            return None
        token = authorization.split(" ", 1)[1].strip()
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT u.* FROM sessions s JOIN users u ON s.user_id = u.id WHERE s.token = ?",
                (token,),
            ).fetchone()
            return dict(row) if row else None

    @app.get("/")
    def serve_index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/curriculum")
    def get_curriculum(user: Optional[Dict[str, Any]] = Depends(_get_user)) -> Dict[str, Any]:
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
                    "locked": (l.phase_id not in FREE_PHASES) and not is_pro_user,
                    "concept": l.concept.replace("`", ""),
                    "real_life": l.real_life.replace("`", ""),
                    "visual_dry_run": l.visual_dry_run.replace("`", ""),
                    "problem": format_challenge(l),
                    "starter_code": l.starter_code,
                    "hints": l.hints,
                    "solution": l.solution if (l.phase_id in FREE_PHASES or is_pro_user) else "",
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

    @app.post("/api/auth/register")
    def register(req: AuthRequest) -> Dict[str, Any]:
        email = req.email.strip().lower()
        if "@" not in email or len(req.password) < 4:
            raise HTTPException(status_code=400, detail="Valid email and password (4+ chars) required.")
        salt = secrets.token_hex(16)
        pw_hash = _hash_password(req.password, salt)
        token = secrets.token_urlsafe(24)
        with sqlite3.connect(db_path) as conn:
            try:
                cur = conn.execute(
                    "INSERT INTO users (email, salt, pw_hash) VALUES (?, ?, ?)",
                    (email, salt, pw_hash),
                )
                uid = cur.lastrowid
                conn.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, uid))
            except sqlite3.IntegrityError:
                raise HTTPException(status_code=409, detail="Account already exists. Please log in.")
        return {"token": token, "email": email, "is_pro": False}

    @app.post("/api/auth/login")
    def login(req: AuthRequest) -> Dict[str, Any]:
        email = req.email.strip().lower()
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if not row or not hmac.compare_digest(_hash_password(req.password, row["salt"]), row["pw_hash"]):
                raise HTTPException(status_code=401, detail="Invalid email or password.")
            token = secrets.token_urlsafe(24)
            conn.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, row["id"]))
        return {"token": token, "email": email, "is_pro": bool(row["is_pro"])}

    @app.post("/api/auth/logout")
    def logout(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
        if authorization and authorization.startswith("Bearer "):
            token = authorization.split(" ", 1)[1].strip()
            with sqlite3.connect(db_path) as conn:
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        return {"ok": True}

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
        with sqlite3.connect(db_path) as conn:
            conn.execute(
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

    # ---- Billing (Demo + Razorpay + Stripe Webhook) ----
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
        with sqlite3.connect(db_path) as conn:
            conn.execute("UPDATE users SET is_pro = 1 WHERE id = ?", (user["id"],))
        return {"ok": True, "is_pro": True}

    @app.post("/api/upgrade")
    def upgrade_to_pro(user: Optional[Dict[str, Any]] = Depends(_get_user)) -> Dict[str, Any]:
        """Demo Pro upgrade endpoint when live payment keys are not configured."""
        if not user:
            raise HTTPException(status_code=401, detail="Please sign in first to upgrade.")
        with sqlite3.connect(db_path) as conn:
            conn.execute("UPDATE users SET is_pro = 1 WHERE id = ?", (user["id"],))
        return {"ok": True, "is_pro": True}

    # ---- GitHub Web Auto-Push via REST API (local gh CLI fallback + OAuth) ----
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
                with sqlite3.connect(db_path) as conn:
                    row = conn.execute("SELECT user_id FROM sessions WHERE token = ?", (sess_tok,)).fetchone()
                    if row and "/" in repo:
                        conn.execute(
                            "UPDATE users SET github_repo = ?, github_token = ? WHERE id = ?",
                            (repo, gh_tok, row[0]),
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
        with sqlite3.connect(db_path) as conn:
            conn.execute(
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
