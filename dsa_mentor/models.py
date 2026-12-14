"""Core data models for the 7-Phase, 24-Topic, 328-Program DSA curriculum."""

from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class TestCase:
    """Single stdin/stdout test case for a program."""

    stdin: str
    expected: str
    description: str


@dataclass(frozen=True)
class Lesson:
    """A single numbered practice program with concept, dry run, hints, and tests."""

    id: str
    number: int
    phase_id: str
    topic_id: str
    title: str
    difficulty: str
    concept: str
    real_life: str
    visual_dry_run: str
    problem: str
    starter_code: str
    hints: List[str] = field(default_factory=list)
    solution: str = ""
    test_cases: List[TestCase] = field(default_factory=list)


@dataclass(frozen=True)
class Topic:
    """A topic within a phase (e.g. '1. Variables, Data Types & Operators')."""

    id: str
    phase_id: str
    title: str
    learn_points: List[str]


@dataclass(frozen=True)
class Phase:
    """A major learning phase (e.g. 'Phase 1: Python Programming Foundations')."""

    id: str
    title: str
    weeks: str
    goal: str
