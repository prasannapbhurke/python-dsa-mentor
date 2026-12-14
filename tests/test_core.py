"""Comprehensive tests for all 328 programs, runner, progress store, and UI."""

from pathlib import Path

from dsa_mentor.curriculum import (
    LESSONS,
    PHASES,
    TOPICS,
    get_lessons_for_topic,
    get_topics_for_phase,
    search_lessons,
)
from dsa_mentor.custom_problems import CustomProblemStore
from dsa_mentor.exporter import auto_push_to_github, configure_github_remote, export_portfolio
from dsa_mentor.progress import ProgressStore
from dsa_mentor.reviewer import review_code
from dsa_mentor.runner import evaluate_test_cases, run_python_code
from dsa_mentor.scaffold import build_scaffold, stress_test_lesson
from dsa_mentor.tracer import trace_python_code


def test_curriculum_structure_is_complete_and_sequential() -> None:
    """Verify all 7 phases, 23 topics, and 328 numbered programs are present."""
    assert len(PHASES) == 7
    assert len(TOPICS) == 24
    assert len(LESSONS) == 328
    assert [l.number for l in LESSONS] == list(range(1, 329))

    for phase in PHASES:
        topics = get_topics_for_phase(phase.id)
        assert topics, f"Phase {phase.id} has no topics"
        for topic in topics:
            if topic.id != "t_custom":
                assert get_lessons_for_topic(topic.id), f"Topic {topic.id} has no lessons"

    assert any(l.number == 42 for l in search_lessons("Armstrong"))


def test_all_328_solutions_pass_their_test_cases() -> None:
    """Every single one of the 328 programs' reference solutions must pass all test cases."""
    for lesson in LESSONS:
        assert lesson.test_cases, f"Lesson {lesson.id} has no test cases"
        results = evaluate_test_cases(lesson.solution, lesson.test_cases)
        for res in results:
            assert res.passed, (
                f"Lesson {lesson.id} ({lesson.title}) failed '{res.description}': "
                f"expected={res.expected!r}, actual={res.actual!r}, stderr={res.stderr!r}"
            )


def test_runner_syntax_error_and_timeout() -> None:
    """Runner should provide mentor tips on SyntaxError and handle infinite loops."""
    bad = run_python_code("If True:\n    print(1)")
    assert bad.returncode != 0
    assert "SyntaxError" in bad.stderr
    assert "Mentor Tip" in bad.mentor_tip

    loop = run_python_code("while True:\n    pass", timeout_sec=0.3)
    assert loop.timed_out is True
    assert "Mentor Tip" in loop.mentor_tip


def test_progress_store_roundtrip_and_mastery(tmp_path: Path) -> None:
    """ProgressStore should persist completed programs, code, and topic mastery."""
    save_file = tmp_path / "progress.json"
    store = ProgressStore(file_path=save_file)
    store.mark_completed("p_001")
    store.set_code("p_019", "print(1)")
    store.set_last_lesson("p_019")
    store.set_topic_mastery("t1", [True, True, False, False, False, False])
    store.set_note("p_019", "Use >= for ties!")

    reloaded = ProgressStore(file_path=save_file)
    assert "p_001" in reloaded.completed_lessons
    assert reloaded.saved_code["p_019"] == "print(1)"
    assert reloaded.last_lesson_id == "p_019"
    assert reloaded.get_topic_mastery("t1") == [True, True, False, False, False, False]
    assert reloaded.get_note("p_019") == "Use >= for ties!"


def test_tracer_and_reviewer() -> None:
    """Tracer should capture line-by-line steps; reviewer should estimate complexity."""
    tr = trace_python_code("arr = [1, 2]\ntotal = 0\nfor x in arr:\n    total += x\nprint(total)\n")
    assert tr.error == ""
    assert len(tr.steps) >= 4
    assert tr.steps[-1].locals_repr["total"] == 3

    notes_o1 = review_code("x = 1 + 2\nprint(x)")
    assert any("O(1)" in n for n in notes_o1)

    notes_pop0 = review_code("q = [1, 2]\nq.pop(0)")
    assert any("deque" in n for n in notes_pop0)


def test_scaffold_stress_and_export(tmp_path: Path) -> None:
    """Scaffold, edge-case stress tester, and portfolio exporter should work end-to-end."""
    lesson = LESSONS[79]  # #80 Find Maximum Element in List
    scaf = build_scaffold(lesson)
    assert "# Step 1:" in scaf
    assert "# TODO:" in scaf

    stress_res = stress_test_lesson(lesson.solution, lesson)
    assert len(stress_res) >= 3
    assert all(r.passed for r in stress_res)

    store = ProgressStore(file_path=tmp_path / "p.json")
    store.mark_completed(lesson.id)
    store.set_code(lesson.id, lesson.solution)
    out_dir = tmp_path / "portfolio"
    cnt, exported_path = export_portfolio(store, output_dir=out_dir)
    assert cnt == 1
    assert (exported_path / "README.md").exists()


def test_auto_push_to_local_bare_remote(tmp_path: Path) -> None:
    """auto_push_to_github should export, commit, and push to a configured git remote."""
    import subprocess

    bare = tmp_path / "remote.git"
    repo = tmp_path / "work"
    subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(bare), str(repo)], check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True)
    (repo / "init.txt").write_text("hi\n", encoding="utf-8")
    subprocess.run(["git", "add", "init.txt"], cwd=str(repo), check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(repo), check=True)
    subprocess.run(["git", "push"], cwd=str(repo), check=True, capture_output=True)

    store = ProgressStore(file_path=tmp_path / "p2.json")
    lesson = LESSONS[0]
    store.mark_completed(lesson.id)
    store.set_code(lesson.id, lesson.solution)

    ok, msg = auto_push_to_github(store, f"Solve {lesson.title}", repo_dir=repo)
    assert ok, msg
    assert "Pushed to GitHub" in msg


def test_custom_problem_store_roundtrip(tmp_path: Path) -> None:
    """CustomProblemStore should save and reload user-created problems."""
    cfile = tmp_path / "custom.json"
    cs = CustomProblemStore(file_path=cfile)
    created = cs.add_problem(
        title="Double Number",
        difficulty="Beginner",
        problem="Read n and print 2*n",
        starter_code="n = int(input())\n",
        stdin_text="5\n",
        expected_text="10",
    )
    assert created.id == "custom_001"
    reloaded = CustomProblemStore(file_path=cfile)
    assert len(reloaded.lessons) == 1
    assert reloaded.lessons[0].title == "[Custom] Double Number"
    assert reloaded.lessons[0].test_cases[0].expected == "10"


def test_settings_and_configure_remote(tmp_path: Path) -> None:
    """ProgressStore settings and configure_github_remote should work with a bare repo."""
    import subprocess

    bare = tmp_path / "bare.git"
    subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)

    store = ProgressStore(file_path=tmp_path / "s.json")
    store.update_settings("alice", str(bare), "alice@example.com", "light", 5, False)
    reloaded = ProgressStore(file_path=tmp_path / "s.json")
    assert reloaded.github_username == "alice"
    assert reloaded.theme == "light"
    assert reloaded.daily_goal == 5
    assert reloaded.auto_push_enabled is False

    ok, msg = configure_github_remote(str(bare), "alice", "alice@example.com", target_dir=tmp_path / "port")
    assert ok, msg


def test_in_process_frozen_fallback() -> None:
    """In-process runner and tracer (used by .exe) should handle print, input, and errors."""
    from dsa_mentor.runner import _run_in_process
    from dsa_mentor.tracer import _trace_in_process

    res = _run_in_process('name = input()\nprint("Hi", name)\n', "World\n", 2.0)
    assert res.returncode == 0
    assert res.stdout.strip() == "Hi World"

    tr = _trace_in_process('x = 10\nprint(x * 2)\n', "", 50)
    assert tr.error == ""
    assert tr.steps[-1].locals_repr["x"] == 10

    inf = _run_in_process("while True:\n    pass\n", "", 2.0)
    assert inf.timed_out is True
    assert "Mentor Tip" in inf.mentor_tip


def test_ui_instantiation_smoke() -> None:
    """Verify the CustomTkinter window initializes and cleans up without errors."""
    from dsa_mentor.ui import DSAMentorApp

    app = DSAMentorApp()
    app.update_idletasks()
    assert app.current_lesson.id in app.lessons_by_id
    app.destroy()
