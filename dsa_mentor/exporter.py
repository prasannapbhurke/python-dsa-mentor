"""One-click GitHub-ready portfolio exporter for solved Python + DSA programs."""

from pathlib import Path
import re
import subprocess
from typing import Tuple

from .curriculum import LESSONS, PHASES, TOPICS
from .paths import get_app_dir
from .progress import ProgressStore


def _slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return clean or "program"


def export_portfolio(store: ProgressStore, output_dir: Path | None = None) -> Tuple[int, Path]:
    """Export all completed programs as organized .py files plus a README.md summary."""
    if output_dir is None:
        output_dir = get_app_dir() / "exported_portfolio"
    output_dir.mkdir(parents=True, exist_ok=True)

    lessons_by_id = {l.id: l for l in LESSONS}
    topics_by_id = {t.id: t for t in TOPICS}

    exported_count = 0
    phase_counts = {p.id: [0, 0] for p in PHASES}  # [done, total]
    for lesson in LESSONS:
        phase_counts[lesson.phase_id][1] += 1
        if lesson.id in store.completed_lessons:
            phase_counts[lesson.phase_id][0] += 1

    exported_links = []
    for lid in sorted(store.completed_lessons):
        lesson = lessons_by_id.get(lid)
        if not lesson:
            continue
        code = store.saved_code.get(lid, lesson.solution)
        topic = topics_by_id[lesson.topic_id]
        topic_dir = output_dir / lesson.phase_id / f"{lesson.topic_id}_{_slugify(topic.title)[:28]}"
        topic_dir.mkdir(parents=True, exist_ok=True)

        fname = f"{lesson.number:03d}_{_slugify(lesson.title)}.py"
        file_path = topic_dir / fname
        header = f'"""{lesson.title} ({lesson.difficulty})\n\n{lesson.concept}\n"""\n\n'
        file_path.write_text(header + code.rstrip() + "\n", encoding="utf-8")
        rel = file_path.relative_to(output_dir).as_posix()
        exported_links.append(f"- [{lesson.title}](./{rel}) — *{lesson.difficulty}*")
        exported_count += 1

    readme_lines = [
        "# Python + DSA Practice Portfolio",
        "",
        f"**Learner:** {store.github_username}" if store.github_username else "",
        f"Solved **{exported_count} / {len(LESSONS)}** programs.",
        "",
        "## Progress by Phase",
        "",
        "| Phase | Completed | Total |",
        "| --- | ---: | ---: |",
    ]
    readme_lines = [line for line in readme_lines if line is not None]
    for p in PHASES:
        done, total = phase_counts[p.id]
        readme_lines.append(f"| {p.title} | {done} | {total} |")

    readme_lines.extend(["", "## Solved Programs", ""])
    if exported_links:
        readme_lines.extend(exported_links)
    else:
        readme_lines.append("_No programs completed yet — solve your first program and export again!_")

    (output_dir / "README.md").write_text("\n".join(readme_lines) + "\n", encoding="utf-8")
    return exported_count, output_dir


def configure_github_remote(
    repo_url: str, username: str = "", email: str = "", target_dir: Path | None = None
) -> Tuple[bool, str]:
    """Initialize git in exported_portfolio (or target_dir), set origin URL, and test connection."""
    if not repo_url.strip():
        return False, "Please enter a GitHub repository URL."
    if target_dir is None:
        target_dir = get_app_dir() / "exported_portfolio"
    target_dir.mkdir(parents=True, exist_ok=True)

    def _git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args], cwd=str(target_dir), capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    if not (target_dir / ".git").exists():
        init_res = _git("init", "-b", "main")
        if init_res.returncode != 0:
            return False, f"git init failed: {init_res.stderr.strip()}"

    if username.strip():
        _git("config", "user.name", username.strip())
    if email.strip():
        _git("config", "user.email", email.strip())

    rem = _git("remote", "get-url", "origin")
    if rem.returncode == 0:
        _git("remote", "set-url", "origin", repo_url.strip())
    else:
        _git("remote", "add", "origin", repo_url.strip())

    check = _git("ls-remote", "--heads", "origin")
    if check.returncode != 0:
        return False, f"Saved remote, but connection check failed: {check.stderr.strip()}"
    return True, f"Connected to {repo_url.strip()}!"


def auto_push_to_github(
    store: ProgressStore, commit_message: str, repo_dir: Path | None = None
) -> Tuple[bool, str]:
    """Export solved portfolio, commit changes, and push to origin."""
    base_dir = repo_dir if repo_dir is not None else get_app_dir()
    portfolio_dir = base_dir / "exported_portfolio"
    count, out_dir = export_portfolio(store, output_dir=portfolio_dir)

    # Prefer standalone portfolio git repo if user configured one, else parent repo
    git_root = portfolio_dir if (portfolio_dir / ".git").exists() else base_dir
    add_target = "." if git_root == portfolio_dir else "exported_portfolio"

    def _git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=str(git_root),
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    if not (git_root / ".git").exists():
        return (
            False,
            f"Exported {count} program(s) to {out_dir}. Open Options -> Save & Connect Repo to enable GitHub push.",
        )

    add_res = _git("add", add_target)
    if add_res.returncode != 0:
        return False, f"git add failed: {add_res.stderr.strip()}"

    diff_res = _git("diff", "--cached", "--quiet")
    if diff_res.returncode == 0:
        return True, f"Exported {count} program(s) — already up to date on GitHub."

    commit_res = _git("commit", "-m", commit_message)
    if commit_res.returncode != 0:
        return False, f"git commit failed: {commit_res.stderr.strip() or commit_res.stdout.strip()}"

    push_res = _git("push", "-u", "origin", "HEAD")
    if push_res.returncode != 0:
        return False, f"Committed locally, but git push failed: {push_res.stderr.strip()}"

    return True, f"Pushed to GitHub: '{commit_message}' ({count} solved)."
