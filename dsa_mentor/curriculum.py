"""Unified 7-Phase, 23-Topic, 328-Program Python + DSA curriculum index."""

from typing import Dict, List
from .models import Lesson, Phase, TestCase, Topic
from .catalog import phase1, phase2, phase3, phase4, phase5, phase6, phase7

__all__ = [
    "Lesson",
    "Phase",
    "TestCase",
    "Topic",
    "PHASES",
    "TOPICS",
    "LESSONS",
    "MASTERY_CRITERIA",
    "DAILY_ROUTINE",
    "get_topics_for_phase",
    "get_lessons_for_topic",
    "search_lessons",
    "format_challenge",
]

MASTERY_CRITERIA: List[str] = [
    "I understand the concept.",
    "I can write basic code without help.",
    "I can solve 5 easy problems.",
    "I can solve 3 medium problems.",
    "I can explain my code line by line.",
    "I can solve a new problem independently.",
]

DAILY_ROUTINE: List[str] = [
    "20 min — Understand concept & dry run",
    "20 min — Code 2-3 basic programs from scratch",
    "40 min — Solve 2-3 problems independently",
    "20 min — Dry run and debug errors",
    "20 min — Revise by rewriting a previous program",
]

PHASES: List[Phase] = [
    Phase("phase1", "Phase 1: Python Foundations", "Weeks 1-3", "Write Python code independently without copying examples."),
    Phase("phase2", "Phase 2: Patterns & Functions", "Weeks 4-5", "Build nested-loop logic and modular functions."),
    Phase("phase3", "Phase 3: Python Data Structures", "Weeks 6-8", "Manipulate lists, strings, tuples, sets, and dicts."),
    Phase("phase4", "Phase 4: DSA Complexity & Sorting", "Weeks 9-10", "Analyze Big O and implement search/sort from scratch."),
    Phase("phase5", "Phase 5: Core DSA Structures", "Weeks 11-15", "Master recursion, linked lists, stacks, queues, and hashing."),
    Phase("phase6", "Phase 6: Advanced DSA", "Weeks 16-21", "Solve trees, heaps, graphs, greedy, backtracking, and DP."),
    Phase("phase7", "Phase 7: Interview Prep & Projects", "Weeks 22-24", "Apply interview patterns and build mini projects."),
]

TOPICS: List[Topic] = [
    Topic("t1", "phase1", "1. Variables, Data Types & Operators (1-15)", ["Variables, int/float/str/bool", "Type conversion", "Arithmetic, comparison, logical, %"]),
    Topic("t2", "phase1", "2. Conditional Statements (16-30)", ["if / if-else / if-elif-else", "Nested if & multiple conditions", "Logical operators"]),
    Topic("t3", "phase1", "3. Loops (31-50)", ["for & while loops", "range(), break, continue", "Nested loops"]),
    Topic("t4", "phase2", "4. Pattern Programming (51-64)", ["Rows and columns", "Nested loop patterns", "Stars, numbers, alphabets"]),
    Topic("t5", "phase2", "5. Functions (65-75)", ["def, parameters, return", "Default & keyword args", "Modular problem solving"]),
    Topic("t6", "phase3", "6. Lists (76-100)", ["Indexing, slicing, append/pop", "Traversal & in-place updates", "Two pointers & frequency"]),
    Topic("t7", "phase3", "7. Strings (101-120)", ["Slicing & immutability", "String methods", "Character frequency & anagrams"]),
    Topic("t8", "phase3", "8. Tuples, Sets & Dictionaries (121-132)", ["Set union/intersection/diff", "Dictionary frequency counting", "Sorting & inverting dicts"]),
    Topic("t9", "phase4", "9. Time & Space Complexity (133-139)", ["Big O: O(1), O(log n), O(n), O(n^2)", "Loop & recursion analysis"]),
    Topic("t10", "phase4", "10. Arrays & Implementation (140-160)", ["Insert, delete, rotate", "Kadane's, XOR, equilibrium", "Merge & pair sums"]),
    Topic("t11", "phase4", "11. Searching Algorithms (161-172)", ["Linear & Binary search", "Bounds & rotated arrays", "Search space reduction"]),
    Topic("t12", "phase4", "12. Sorting Algorithms (173-184)", ["Bubble, Selection, Insertion", "Merge, Quick, Counting sort", "Intervals & Kth largest"]),
    Topic("t13", "phase5", "13. Recursion (185-196)", ["Base case & call stack", "Fast power & subsequences"]),
    Topic("t14", "phase5", "14. Linked Lists (197-215)", ["Singly & Doubly linked lists", "Reverse, middle, cycle detection"]),
    Topic("t15", "phase5", "15. Stack & Queue (216-230)", ["LIFO/FIFO, deque, circular queue", "Monotonic stack & min stack"]),
    Topic("t16", "phase5", "16. Hashing (231-240)", ["Frequency maps & prefix sums", "Two Sum, anagrams, sliding window"]),
    Topic("t17", "phase6", "17. Trees & BST (241-256)", ["DFS/BFS traversals", "BST insert/delete/validate", "Height, diameter, LCA"]),
    Topic("t18", "phase6", "18. Heap & Priority Queue (257-264)", ["Min/Max heap with heapq", "Top-K & streaming median"]),
    Topic("t19", "phase6", "19. Graphs (265-279)", ["Adj list/matrix, BFS, DFS", "Cycles, topo sort, Dijkstra, MST"]),
    Topic("t20", "phase6", "20. Greedy Algorithms (280-287)", ["Activity selection & intervals", "Fractional knapsack & platforms"]),
    Topic("t21", "phase6", "21. Backtracking & DP (288-304)", ["Subsets, permutations, N-Queens", "Memoization & 1D/2D tabulation"]),
    Topic("t22", "phase7", "22. Interview Patterns (305-320)", ["Two pointers, sliding window, prefix sum", "Monotonic stack, BFS/DFS, DP"]),
    Topic("t23", "phase7", "23. Mini Projects (321-328)", ["CLI systems using dicts, stacks, heaps"]),
    Topic("t_custom", "phase7", "24. My Custom Problems", ["Your own LeetCode, college, or interview problems"]),
]

LESSONS: List[Lesson] = (
    phase1.LESSONS
    + phase2.LESSONS
    + phase3.LESSONS
    + phase4.LESSONS
    + phase5.LESSONS
    + phase6.LESSONS
    + phase7.LESSONS
)


def get_topics_for_phase(phase_id: str) -> List[Topic]:
    return [t for t in TOPICS if t.phase_id == phase_id]


def get_lessons_for_topic(topic_id: str) -> List[Lesson]:
    return [l for l in LESSONS if l.topic_id == topic_id]


def search_lessons(query: str) -> List[Lesson]:
    q = query.strip().lower()
    if not q:
        return []
    return [l for l in LESSONS if q in l.title.lower() or q in l.concept.lower()]


def _clean_md(text: str) -> str:
    """Remove raw markdown backticks so text reads cleanly in plain text widgets."""
    return text.replace("`", "")


def format_challenge(lesson: Lesson) -> str:
    """Build a clear, beginner-friendly challenge view with examples and dry run for any lesson."""
    parts: List[str] = []

    # 1. Task description (strip inline Example: if we are rendering full examples below)
    prob = _clean_md(lesson.problem).strip()
    parts.append(f"TASK\n{prob}")

    # 2. Concept & Real-Life Analogy
    parts.append(
        f"WHAT YOU NEED TO KNOW\n{_clean_md(lesson.concept).strip()}\n\n"
        f"Real-Life Analogy: {_clean_md(lesson.real_life).strip()}"
    )

    # 3. Concrete Input -> Output Examples from test_cases
    if lesson.test_cases:
        ex_lines = ["EXAMPLES"]
        for idx, tc in enumerate(lesson.test_cases[:3], start=1):
            ex_lines.append(f"\nExample {idx} ({tc.description}):")
            if tc.stdin.strip():
                indented_in = "\n".join(f"    {ln}" for ln in tc.stdin.strip().splitlines())
                ex_lines.append(f"  Input:\n{indented_in}")
            else:
                ex_lines.append("  Input: (none)")
            indented_out = "\n".join(f"    {ln}" for ln in tc.expected.strip().splitlines())
            ex_lines.append(f"  Output:\n{indented_out}")
        parts.append("\n".join(ex_lines))

    # 4. Step-by-step Dry Run
    if lesson.visual_dry_run.strip():
        parts.append(f"STEP-BY-STEP WALKTHROUGH\n{_clean_md(lesson.visual_dry_run).strip()}")

    return "\n\n" + ("\n\n" + "-" * 44 + "\n\n").join(parts) if False else ("\n\n" + "-" * 44 + "\n\n").join(parts)
