<div align="center">

# Python + DSA Mentor

**An interactive desktop application to learn Python programming and Data Structures & Algorithms from zero to interview-ready through 328 hands-on coding programs.**

![Python](https://img.shields.io/badge/Python-3.14-3776AB?style=for-the-badge&logo=python&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/CustomTkinter-6.0-1F6AA5?style=for-the-badge)
![Pytest](https://img.shields.io/badge/Pytest-Verified-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)
![CI](https://github.com/prasannapbhurke/python-dsa-mentor/actions/workflows/tests.yml/badge.svg)

[Overview](#project-overview) • [Features](#key-features) • [Architecture](#system-architecture) • [Installation](#installation-and-setup) • [Usage](#usage-guide) • [Structure](#project-structure)

</div>

---

## Table of Contents

- [Project Overview](#project-overview)
- [Key Features](#key-features)
- [Screenshots and Demo](#screenshots-and-demo)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [How It Works](#how-it-works)
- [Installation and Setup](#installation-and-setup)
- [Usage Guide](#usage-guide)
- [Project Structure](#project-structure)
- [Configuration](#configuration)
- [Future Improvements](#future-improvements)
- [Contributing](#contributing)
- [License](#license)
- [Author](#author)

---

## Project Overview

Many learners understand DSA theory conceptually—knowing what arrays, stacks, trees, or sorting algorithms do—yet struggle to translate that logic into working Python code. **Python + DSA Mentor** bridges that gap by turning a 7-phase, 23-topic, 328-program roadmap into a guided desktop coding environment.

---

## Key Features

- **7-Phase, 23-Topic, 328-Program Curriculum:** Gradual progression from `print("Hello World")` (#1), conditionals, loops, patterns, and functions up through lists, strings, dictionaries, searching, sorting, recursion, linked lists, stacks/queues, hashing, trees/BST, heaps, graphs, greedy, backtracking/DP, interview patterns, and 8 mini projects (#328).
- **Safe Python Runner & Test Checker:** Executes code in an isolated subprocess with a 3-second timeout and mentor-style error tips for `SyntaxError`, `IndentationError`, `NameError`, `ValueError`, `EOFError`, `IndexError`, and `ZeroDivisionError`.
- **Interactive Line-by-Line Code Visualizer:** Traces Python execution via `sys.settrace` and renders live arrays (with pointer labels), dictionaries, linked lists, binary trees, and scalar variables on a canvas.
- **Smart Mentor Code Review:** Uses Python's `ast` module to estimate time complexity (`O(1)`, `O(n)`, `O(n^2)`), flag `list.pop(0)`, detect unused variables, and check "without built-in" practice rules.
- **Scaffold Mode & Edge-Case Stress Tester:** Generates `# TODO` step-by-step skeletons and tests user code against edge-case inputs compared with the reference solution.
- **Study Routine Timer, Revision & Mock Interview Mode:** Includes a 5-stage 120-minute routine timer, random solved-program revision, and a 30-minute 3-problem Mock Interview mode with hints locked.
- **Mastery Tracker, Notes & Cheat Sheet:** Saves a 6-item mastery checklist per topic, personal notes per program, and includes a built-in Python & Big-O quick reference.
- **One-Click Portfolio Export & Auto-Push to GitHub:** Exports solved programs into `exported_portfolio/` with a generated `README.md` and can automatically commit and push after all tests pass.

---

## Screenshots and Demo

| View | Description |
| --- | --- |
| Main 3-Pane Workspace | Left roadmap sidebar (Phase/Topic/Level/Search), center lesson & visualizer tabs, right Python editor & console. |
| Visualizer Tab | Step-by-step line trace with live array/pointer, linked list, and binary tree canvas. |

---

## Technology Stack

| Category | Technology |
| --- | --- |
| Language | Python 3.14 |
| Desktop UI | CustomTkinter 6.0, Tkinter (`tk.Canvas`, `tk.Text`) |
| Code Analysis & Tracing | Python `ast`, `sys.settrace`, `subprocess` |
| Persistence | Local JSON (`data/progress.json`) |
| Testing | `pytest` |
| Version Control | `git` / GitHub CLI (`gh`) |

---

## System Architecture

```mermaid
flowchart LR
    UI["DSAMentorApp (ui.py)"] --> Cur["Curriculum (curriculum.py + catalog/)"]
    UI --> Run["Runner (runner.py)"]
    UI --> Trace["Tracer (tracer.py)"]
    Trace --> Viz["DataStructureCanvas (visualizer.py)"]
    UI --> Rev["AST Reviewer (reviewer.py)"]
    UI --> Scaf["Scaffold & Stress Test (scaffold.py)"]
    UI --> Store["ProgressStore (progress.py)"]
    UI --> Exp["Portfolio Exporter & Git Auto-Push (exporter.py)"]
```

The CustomTkinter UI coordinates navigation across the 328-program catalog, delegates execution and tracing to isolated Python subprocesses, runs AST-based static review, persists progress locally, and optionally exports and pushes solved programs via `git`.

---

## How It Works

1. Pick a **Phase**, **Topic**, or search by `#number` or keyword in the left sidebar.
2. Read the **Challenge** and **Concept & Dry Run** tabs.
3. Write Python code in the editor (with line numbers, `Tab` = 4 spaces, and auto-indent after `:`), or click **Scaffold** for a guided skeleton.
4. Click **Check Tests** (`Ctrl+Enter`) to verify against test cases and receive **Smart Mentor Code Review** feedback.
5. When all tests pass and **Auto-Push** is enabled, the app exports your solved `.py` files to `exported_portfolio/`, commits, and pushes to GitHub in the background.

---

## Installation and Setup

### Prerequisites
- Python 3.11+ (tested on Python 3.14)
- `git` (optional, required for Auto-Push to GitHub)

### Local Setup

```powershell
git clone https://github.com/prasannapbhurke/python-dsa-mentor.git
cd python-dsa-mentor
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Run Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

### Launch Desktop App

```powershell
.\.venv\Scripts\python.exe app.py
```

---

## Usage Guide

- **Step through code:** Open the **Visualizer** tab and click **Trace Code**, then use `< Prev`, `Next >`, or `Play`.
- **Test edge cases:** Click **Stress Test** in the editor toolbar.
- **Practice without hints:** Click **Start Mock Interview** in the top bar for a 30-minute, 3-problem session.
- **Export manually:** Click **Export Portfolio** to generate `exported_portfolio/` and its `README.md`.

---

## Project Structure

```text
python-dsa-mentor/
├── app.py                  # Desktop app entry point
├── requirements.txt        # Python dependencies
├── dsa_mentor/
│   ├── models.py           # Phase, Topic, Lesson, TestCase dataclasses
│   ├── curriculum.py       # 7-phase, 23-topic, 328-program index
│   ├── catalog/            # phase1.py .. phase7.py (Programs 1-328)
│   ├── runner.py           # Subprocess Python runner & test evaluator
│   ├── tracer.py           # sys.settrace line-by-line execution tracer
│   ├── visualizer.py       # tk.Canvas data structure renderer
│   ├── reviewer.py         # AST complexity & style reviewer
│   ├── scaffold.py         # # TODO scaffold & edge-case stress tester
│   ├── exporter.py         # Portfolio exporter & git auto-push helper
│   ├── progress.py         # JSON progress, mastery & notes store
│   └── ui.py               # CustomTkinter 3-pane desktop UI
└── tests/
    └── test_core.py        # Unit & curriculum verification tests
```

---

## Configuration

No environment variables or API keys are required. User progress is stored locally in `data/progress.json` (gitignored).

---

## Future Improvements

- Daily study streak and calendar activity heatmap
- Spaced repetition review queue for starred problems

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Commit your changes (`git commit -m "Add my feature"`)
4. Push to the branch (`git push origin feature/my-feature`)
5. Open a Pull Request

---

## License

No license file is currently included in this repository.

---

## Author

- **Prasanna Bhurke** ([@prasannapbhurke](https://github.com/prasannapbhurke)) — `prasannapbhurke@gmail.com`
