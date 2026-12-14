"""One-click GitHub-ready portfolio exporter for solved Python + DSA programs."""

from pathlib import Path
import re
import subprocess
from typing import Tuple

from .curriculum import LESSONS, PHASES, TOPICS
from .progress import ProgressStore


def _slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return clean or "program"


def export_portfolio(store: ProgressStore, output_dir: Path | None = None) -> Tuple[int, Path]:
    """Export all completed programs as organized .py files plus a README.md summary."""
    if output_dir is None:
        output_dir = Path(__file__).resolve().parent.parent / "exported_portfolio"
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
        f"Solved **{exported_count} / {len(LESSONS)}** programs.",
        "",
        "## Progress by Phase",
        "",
        "| Phase | Completed | Total |",
        "| --- | ---: | ---: |",
    ]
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


def auto_push_to_github(
    store: ProgressStore, commit_message: str, repo_dir: Path | None = None
) -> Tuple[bool, str]:
    """Export solved portfolio, commit changes in exported_portfolio/, and push to origin."""
    if repo_dir is None:
        repo_dir = Path(__file__).resolve().parent.parent

    count, out_dir = export_portfolio(store, output_dir=repo_dir / "exported_portfolio")

    def _git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=20,
        )

    if not (repo_dir / ".git").exists():
        return False, f"Exported {count} program(s) to {out_dir}, but no .git repository was found."

    add_res = _git("add", "exported_portfolio")
    if add_res.returncode != 0:
        return False, f"git add failed: {add_res.stderr.strip()}"

    diff_res = _git("diff", "--cached", "--quiet")
    if diff_res.returncode == 0:
        return True, f"Exported {count} program(s) — already up to date on GitHub."

    commit_res = _git("commit", "-m", commit_message)
    if commit_res.returncode != 0:
        return False, f"git commit failed: {commit_res.stderr.strip() or commit_res.stdout.strip()}"

    push_res = _git("push")
    if push_res.returncode != 0:
        return False, f"Committed locally, but git push failed: {push_res.stderr.strip()}"

    return True, f"Pushed to GitHub: '{commit_message}' ({count} solved)."
