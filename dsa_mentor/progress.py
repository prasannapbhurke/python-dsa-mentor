"""JSON persistence for lesson completion, saved code, topic mastery, and active lesson."""

import json
from pathlib import Path
from typing import Dict, List, Set

from .paths import get_app_dir


class ProgressStore:
    """Persists user progress, per-lesson code, and per-topic 6-step mastery checklist."""

    def __init__(self, file_path: Path | None = None) -> None:
        if file_path is None:
            file_path = get_app_dir() / "data" / "progress.json"
        self.file_path = file_path
        self.completed_lessons: Set[str] = set()
        self.saved_code: Dict[str, str] = {}
        self.topic_mastery: Dict[str, List[bool]] = {}
        self.notes: Dict[str, str] = {}
        self.last_lesson_id: str = "p_019"
        self.auto_push_enabled: bool = True
        self.github_username: str = ""
        self.github_repo_url: str = ""
        self.git_email: str = ""
        self.theme: str = "dark"
        self.daily_goal: int = 3
        self.load()

    def load(self) -> None:
        """Load progress from disk if the JSON file exists and is valid."""
        if not self.file_path.exists():
            return
        try:
            raw = json.loads(self.file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        self.completed_lessons = set(raw.get("completed_lessons", []))
        self.saved_code = dict(raw.get("saved_code", {}))
        self.topic_mastery = dict(raw.get("topic_mastery", {}))
        self.notes = dict(raw.get("notes", {}))
        self.last_lesson_id = str(raw.get("last_lesson_id", "p_019"))
        self.auto_push_enabled = bool(raw.get("auto_push_enabled", True))
        self.github_username = str(raw.get("github_username", ""))
        self.github_repo_url = str(raw.get("github_repo_url", ""))
        self.git_email = str(raw.get("git_email", ""))
        self.theme = str(raw.get("theme", "dark"))
        self.daily_goal = int(raw.get("daily_goal", 3))

    def save(self) -> None:
        """Write current progress to disk."""
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "completed_lessons": sorted(self.completed_lessons),
            "saved_code": self.saved_code,
            "topic_mastery": self.topic_mastery,
            "notes": self.notes,
            "last_lesson_id": self.last_lesson_id,
            "auto_push_enabled": self.auto_push_enabled,
            "github_username": self.github_username,
            "github_repo_url": self.github_repo_url,
            "git_email": self.git_email,
            "theme": self.theme,
            "daily_goal": self.daily_goal,
        }
        self.file_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def mark_completed(self, lesson_id: str) -> None:
        self.completed_lessons.add(lesson_id)
        self.save()

    def set_code(self, lesson_id: str, code: str) -> None:
        self.saved_code[lesson_id] = code
        self.save()

    def set_last_lesson(self, lesson_id: str) -> None:
        self.last_lesson_id = lesson_id
        self.save()

    def get_topic_mastery(self, topic_id: str, size: int = 6) -> List[bool]:
        checks = self.topic_mastery.get(topic_id, [False] * size)
        if len(checks) != size:
            checks = (checks + [False] * size)[:size]
        return list(checks)

    def set_topic_mastery(self, topic_id: str, checks: List[bool]) -> None:
        self.topic_mastery[topic_id] = list(checks)
        self.save()

    def get_note(self, lesson_id: str) -> str:
        return self.notes.get(lesson_id, "")

    def set_note(self, lesson_id: str, text: str) -> None:
        self.notes[lesson_id] = text
        self.save()

    def set_auto_push(self, enabled: bool) -> None:
        self.auto_push_enabled = enabled
        self.save()

    def update_settings(
        self,
        github_username: str,
        github_repo_url: str,
        git_email: str,
        theme: str,
        daily_goal: int,
        auto_push_enabled: bool,
    ) -> None:
        self.github_username = github_username.strip()
        self.github_repo_url = github_repo_url.strip()
        self.git_email = git_email.strip()
        self.theme = theme
        self.daily_goal = max(1, daily_goal)
        self.auto_push_enabled = auto_push_enabled
        self.save()
