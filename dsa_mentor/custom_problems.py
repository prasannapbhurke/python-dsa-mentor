"""Persistence for user-created custom DSA problems."""

import json
from pathlib import Path
from typing import List

from .models import Lesson, TestCase
from .paths import get_app_dir


class CustomProblemStore:
    """Loads and saves user-created problems in data/custom_problems.json."""

    def __init__(self, file_path: Path | None = None) -> None:
        if file_path is None:
            file_path = get_app_dir() / "data" / "custom_problems.json"
        self.file_path = file_path
        self.lessons: List[Lesson] = []
        self.load()

    def load(self) -> None:
        self.lessons = []
        if not self.file_path.exists():
            return
        try:
            raw = json.loads(self.file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        for idx, item in enumerate(raw, start=1):
            tests = [
                TestCase(
                    stdin=tc.get("stdin", ""),
                    expected=tc.get("expected", ""),
                    description=tc.get("description", "Custom Test"),
                )
                for tc in item.get("test_cases", [])
            ]
            self.lessons.append(
                Lesson(
                    id=item.get("id", f"custom_{idx:03d}"),
                    number=328 + idx,
                    phase_id="phase7",
                    topic_id="t_custom",
                    title=item.get("title", f"Custom #{idx}"),
                    difficulty=item.get("difficulty", "Easy"),
                    concept=item.get("concept", "Custom user-added practice problem."),
                    real_life=item.get("real_life", "Practice problem added to your personal library."),
                    visual_dry_run=item.get("visual_dry_run", "Use the Visualizer tab to trace your code!"),
                    problem=item.get("problem", ""),
                    starter_code=item.get("starter_code", "# Write your solution below\n"),
                    hints=list(item.get("hints", ["Break the problem into small steps."])),
                    solution=item.get("solution", ""),
                    test_cases=tests,
                )
            )

    def add_problem(
        self,
        title: str,
        difficulty: str,
        problem: str,
        starter_code: str,
        stdin_text: str,
        expected_text: str,
        hint: str = "",
        solution: str = "",
    ) -> Lesson:
        """Create, persist, and return a new custom Lesson."""
        next_idx = len(self.lessons) + 1
        lesson = Lesson(
            id=f"custom_{next_idx:03d}",
            number=328 + next_idx,
            phase_id="phase7",
            topic_id="t_custom",
            title=f"[Custom] {title.strip()}",
            difficulty=difficulty,
            concept="Custom problem added to your personal DSA library.",
            real_life="Your own LeetCode, college, or interview practice question.",
            visual_dry_run="Use the Visualizer tab to trace your code line by line!",
            problem=problem.strip(),
            starter_code=starter_code or "# Write your Python solution below\n",
            hints=[hint.strip()] if hint.strip() else ["Break the problem into input, logic, and output."],
            solution=solution.strip(),
            test_cases=[TestCase(stdin=stdin_text, expected=expected_text.strip(), description="Custom Test 1")],
        )
        self.lessons.append(lesson)
        self._save()
        return lesson

    def _save(self) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {
                "id": l.id,
                "title": l.title,
                "difficulty": l.difficulty,
                "concept": l.concept,
                "real_life": l.real_life,
                "visual_dry_run": l.visual_dry_run,
                "problem": l.problem,
                "starter_code": l.starter_code,
                "hints": l.hints,
                "solution": l.solution,
                "test_cases": [
                    {"stdin": tc.stdin, "expected": tc.expected, "description": tc.description}
                    for tc in l.test_cases
                ],
            }
            for l in self.lessons
        ]
        self.file_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
