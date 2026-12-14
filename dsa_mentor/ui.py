"""CustomTkinter desktop UI for Python + DSA Mentor (all 6 pro learning features)."""

import random
import threading
import tkinter as tk
from typing import Dict, List, Optional
import customtkinter as ctk

from .curriculum import (
    DAILY_ROUTINE,
    LESSONS,
    MASTERY_CRITERIA,
    PHASES,
    TOPICS,
    Lesson,
    Phase,
    Topic,
    format_challenge,
    get_lessons_for_topic,
    get_topics_for_phase,
    search_lessons,
)
from .custom_problems import CustomProblemStore
from .exporter import auto_push_to_github, configure_github_remote, export_portfolio
from .progress import ProgressStore
from .reviewer import review_code
from .runner import evaluate_test_cases, run_python_code
from .scaffold import build_scaffold, stress_test_lesson
from .tracer import TraceStep, trace_python_code
from .visualizer import DataStructureCanvas

_ROUTINE_STAGES = {
    "Concept (20m)": 20 * 60,
    "Scratch (20m)": 20 * 60,
    "Solve (40m)": 40 * 60,
    "Debug (20m)": 20 * 60,
    "Revise (20m)": 20 * 60,
}

_CHEAT_SHEET = (
    "PYTHON SYNTAX & BIG-O CHEAT SHEET\n"
    "----------------------------------\n"
    "Input:  n = int(input()) | arr = [int(x) for x in input().split()]\n"
    "Loops:  for i in range(start, stop, step):  |  while cond:\n"
    "List:   append(x) O(1), pop() O(1), pop(0) O(n), sort() O(n log n)\n"
    "Dict:   d[k] = v, d.get(k, 0), k in d  -> O(1) avg\n"
    "Set:    s.add(x), x in s, a | b, a & b -> O(1) lookup\n"
    "Deque:  from collections import deque -> append/popleft O(1)\n"
    "Heap:   import heapq -> heappush/heappop O(log n) (min-heap)\n\n"
    "BIG-O COMPLEXITY GUIDE\n"
    "  O(1)       Hash lookup, array index\n"
    "  O(log n)   Binary search, balanced BST\n"
    "  O(n)       Single loop, two pointers, sliding window\n"
    "  O(n log n) Merge sort, Quick sort, sorting\n"
    "  O(n^2)     Nested loops, Bubble/Selection/Insertion sort\n"
    "  O(2^n)     Subsets / naive recursion\n"
)


class DSAMentorApp(ctk.CTk):
    """Main desktop window for interactive Python + DSA learning."""

    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Python + DSA Mentor — Zero to Interview Ready")
        self.geometry("1420x880")
        self.minsize(1100, 720)

        self.store = ProgressStore()
        ctk.set_appearance_mode(self.store.theme)
        self.custom_store = CustomProblemStore()
        self.all_lessons: List[Lesson] = list(LESSONS) + list(self.custom_store.lessons)
        self.lessons_by_id: Dict[str, Lesson] = {l.id: l for l in self.all_lessons}
        self.phases_by_id: Dict[str, Phase] = {p.id: p for p in PHASES}
        self.topics_by_id: Dict[str, Topic] = {t.id: t for t in TOPICS}

        self.current_lesson: Lesson = self.lessons_by_id.get(
            self.store.last_lesson_id, LESSONS[0]
        )
        self.selected_phase_id: str = self.current_lesson.phase_id
        self.selected_topic_id: str = self.current_lesson.topic_id

        self.lesson_buttons: Dict[str, ctk.CTkButton] = {}
        self.mastery_vars: List[tk.BooleanVar] = []
        self.hints_revealed: int = 0
        self.solution_revealed: bool = False
        self.editor_font_size: int = 14

        # Visualizer state
        self.trace_steps: List[TraceStep] = []
        self.trace_idx: int = 0
        self.trace_playing: bool = False

        # Routine timer state
        self.timer_seconds: int = _ROUTINE_STAGES["Concept (20m)"]
        self.timer_running: bool = False

        # Mock interview state
        self.mock_active: bool = False
        self.mock_queue: List[str] = []
        self.mock_seconds: int = 0

        self._build_layout()
        self._sync_selectors_to_current_lesson()
        self.load_lesson(self.current_lesson.id)
        self._tick_timers()

    def _build_layout(self) -> None:
        """Create Top Bar + 3-column workspace."""
        self.grid_columnconfigure(0, weight=0, minsize=305)
        self.grid_columnconfigure(1, weight=1, minsize=430)
        self.grid_columnconfigure(2, weight=1, minsize=460)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)

        # ---- Top Study & Interview Bar ----
        topbar = ctk.CTkFrame(self, height=44, corner_radius=0, fg_color="#1A202C")
        topbar.grid(row=0, column=0, columnspan=3, sticky="ew")

        ctk.CTkLabel(
            topbar, text="Study Routine:", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(side="left", padx=(14, 6), pady=8)

        self.stage_menu = ctk.CTkOptionMenu(
            topbar,
            values=list(_ROUTINE_STAGES.keys()),
            width=140,
            command=self._on_stage_changed,
        )
        self.stage_menu.pack(side="left", padx=4)

        self.timer_label = ctk.CTkLabel(
            topbar, text="20:00", font=ctk.CTkFont(family="Consolas", size=14, weight="bold"),
            text_color="#68D391",
        )
        self.timer_label.pack(side="left", padx=8)

        self.timer_btn = ctk.CTkButton(
            topbar, text="Start", width=65, height=26, command=self._toggle_timer
        )
        self.timer_btn.pack(side="left", padx=3)

        ctk.CTkButton(
            topbar, text="Reset", width=60, height=26, fg_color="#4A5568",
            command=self._reset_timer,
        ).pack(side="left", padx=3)

        # Right side of topbar: Mock Interview & Revision
        self.mock_btn = ctk.CTkButton(
            topbar, text="Start Mock Interview", width=155, height=28,
            fg_color="#805AD5", hover_color="#6B46C1",
            command=self._toggle_mock_interview,
        )
        self.mock_btn.pack(side="right", padx=(6, 14), pady=8)

        self.mock_status_label = ctk.CTkLabel(
            topbar, text="", font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color="#D6BCFA",
        )
        self.mock_status_label.pack(side="right", padx=6)

        ctk.CTkButton(
            topbar, text="Revise Solved", width=115, height=28,
            fg_color="#2B6CB0", command=self._start_revision,
        ).pack(side="right", padx=6)

        ctk.CTkButton(
            topbar, text="Export Portfolio", width=125, height=28,
            fg_color="#2C7A7B", hover_color="#234E52", command=self._export_portfolio,
        ).pack(side="right", padx=6)

        ctk.CTkButton(
            topbar, text="Options", width=80, height=28,
            fg_color="#4A5568", hover_color="#2D3748", command=self._open_options_dialog,
        ).pack(side="right", padx=4)

        self.auto_push_var = tk.BooleanVar(value=self.store.auto_push_enabled)
        self.auto_push_switch = ctk.CTkSwitch(
            topbar, text="Auto-Push", variable=self.auto_push_var, width=95,
            command=lambda: self.store.set_auto_push(self.auto_push_var.get()),
        )
        self.auto_push_switch.pack(side="right", padx=6)

        # ---- Left Sidebar ----
        self.sidebar = ctk.CTkFrame(self, width=305, corner_radius=0)
        self.sidebar.grid(row=1, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_rowconfigure(8, weight=1)
        self.sidebar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.sidebar, text="Python + DSA Mentor", font=ctk.CTkFont(size=19, weight="bold")
        ).grid(row=0, column=0, padx=14, pady=(12, 2), sticky="w")

        self.progress_label = ctk.CTkLabel(
            self.sidebar, text="Overall: 0 / 328", font=ctk.CTkFont(size=12), text_color="#A0AEC0"
        )
        self.progress_label.grid(row=1, column=0, padx=14, pady=(0, 4), sticky="w")

        self.progress_bar = ctk.CTkProgressBar(self.sidebar)
        self.progress_bar.grid(row=2, column=0, padx=14, pady=(0, 8), sticky="ew")
        self.progress_bar.set(0)

        self.phase_menu = ctk.CTkOptionMenu(
            self.sidebar, values=[p.title for p in PHASES], command=self._on_phase_selected
        )
        self.phase_menu.grid(row=3, column=0, padx=14, pady=(0, 6), sticky="ew")

        self.topic_menu = ctk.CTkOptionMenu(
            self.sidebar, values=["Topic"], command=self._on_topic_selected
        )
        self.topic_menu.grid(row=4, column=0, padx=14, pady=(0, 6), sticky="ew")

        filter_row = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        filter_row.grid(row=5, column=0, padx=14, pady=(0, 6), sticky="ew")
        filter_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(filter_row, text="Level:", font=ctk.CTkFont(size=11)).grid(row=0, column=0, padx=(0, 6))
        self.diff_filter = ctk.CTkOptionMenu(
            filter_row, values=["All", "Beginner", "Easy", "Medium"],
            width=95, command=lambda _v: self._render_program_list()
        )
        self.diff_filter.grid(row=0, column=1, sticky="ew")

        ctk.CTkButton(
            filter_row, text="+ Add", width=55, fg_color="#2B6CB0",
            command=self._open_add_problem_dialog
        ).grid(row=0, column=2, padx=(6, 0))

        self.search_var = tk.StringVar()
        self.search_entry = ctk.CTkEntry(
            self.sidebar, textvariable=self.search_var,
            placeholder_text="Search #num or keyword..."
        )
        self.search_entry.grid(row=6, column=0, padx=14, pady=(0, 6), sticky="ew")
        self.search_entry.bind("<KeyRelease>", lambda _e: self._render_program_list())

        self.topic_progress_label = ctk.CTkLabel(
            self.sidebar, text="", font=ctk.CTkFont(size=11, weight="bold"), text_color="#90CDF4"
        )
        self.topic_progress_label.grid(row=7, column=0, padx=14, pady=(0, 4), sticky="w")

        self.roadmap_scroll = ctk.CTkScrollableFrame(self.sidebar, fg_color="transparent")
        self.roadmap_scroll.grid(row=8, column=0, padx=6, pady=(0, 10), sticky="nsew")
        self.roadmap_scroll.grid_columnconfigure(0, weight=1)

        # ---- Center Lesson Pane ----
        self.lesson_pane = ctk.CTkFrame(self, corner_radius=10)
        self.lesson_pane.grid(row=1, column=1, padx=(10, 5), pady=10, sticky="nsew")
        self.lesson_pane.grid_rowconfigure(2, weight=1)
        self.lesson_pane.grid_columnconfigure(0, weight=1)

        self.phase_badge = ctk.CTkLabel(
            self.lesson_pane, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color="#63B3ED"
        )
        self.phase_badge.grid(row=0, column=0, padx=16, pady=(12, 2), sticky="w")

        header_row = ctk.CTkFrame(self.lesson_pane, fg_color="transparent")
        header_row.grid(row=1, column=0, padx=16, pady=(0, 6), sticky="ew")
        header_row.grid_columnconfigure(0, weight=1)

        self.lesson_title = ctk.CTkLabel(
            header_row, text="", font=ctk.CTkFont(size=18, weight="bold"),
            anchor="w", wraplength=390, justify="left"
        )
        self.lesson_title.grid(row=0, column=0, sticky="w")

        self.difficulty_badge = ctk.CTkLabel(
            header_row, text="", font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#2D3748", corner_radius=6, padx=8, pady=3
        )
        self.difficulty_badge.grid(row=0, column=1, padx=(8, 0), sticky="e")

        self.tabs = ctk.CTkTabview(self.lesson_pane)
        self.tabs.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="nsew")
        self.tab_problem = self.tabs.add("Challenge")
        self.tab_concept = self.tabs.add("Concept & Dry Run")
        self.tab_viz = self.tabs.add("Visualizer")
        self.tab_hints = self.tabs.add("Mentor Hints")
        self.tab_mastery = self.tabs.add("Mastery & Notes")

        # Challenge tab
        self.tab_problem.grid_rowconfigure(0, weight=1)
        self.tab_problem.grid_columnconfigure(0, weight=1)
        self.problem_box = ctk.CTkTextbox(self.tab_problem, wrap="word", font=ctk.CTkFont(size=14))
        self.problem_box.grid(row=0, column=0, padx=6, pady=6, sticky="nsew")

        # Concept tab
        self.tab_concept.grid_rowconfigure(0, weight=1)
        self.tab_concept.grid_columnconfigure(0, weight=1)
        self.concept_box = ctk.CTkTextbox(self.tab_concept, wrap="word", font=ctk.CTkFont(size=14))
        self.concept_box.grid(row=0, column=0, padx=6, pady=6, sticky="nsew")

        # Visualizer tab
        self._build_visualizer_tab()

        # Hints tab
        self.tab_hints.grid_rowconfigure(1, weight=1)
        self.tab_hints.grid_columnconfigure(0, weight=1)
        hint_btn_row = ctk.CTkFrame(self.tab_hints, fg_color="transparent")
        hint_btn_row.grid(row=0, column=0, padx=6, pady=6, sticky="ew")

        self.next_hint_btn = ctk.CTkButton(hint_btn_row, text="Reveal Next Hint", command=self._reveal_next_hint)
        self.next_hint_btn.pack(side="left", padx=(0, 8))

        self.show_solution_btn = ctk.CTkButton(
            hint_btn_row, text="Show Solution", fg_color="#4A5568", hover_color="#2D3748",
            command=self._reveal_solution
        )
        self.show_solution_btn.pack(side="left")

        self.hints_box = ctk.CTkTextbox(self.tab_hints, wrap="word", font=ctk.CTkFont(size=13))
        self.hints_box.grid(row=1, column=0, padx=6, pady=(0, 6), sticky="nsew")

        # Mastery & Notes tab
        self.tab_mastery.grid_rowconfigure(0, weight=1)
        self.tab_mastery.grid_columnconfigure(0, weight=1)
        self.mastery_scroll = ctk.CTkScrollableFrame(self.tab_mastery, fg_color="transparent")
        self.mastery_scroll.grid(row=0, column=0, padx=4, pady=4, sticky="nsew")
        self.mastery_scroll.grid_columnconfigure(0, weight=1)

        # ---- Right Editor & Console Pane ----
        self.editor_pane = ctk.CTkFrame(self, corner_radius=10)
        self.editor_pane.grid(row=1, column=2, padx=(5, 10), pady=10, sticky="nsew")
        self.editor_pane.grid_rowconfigure(1, weight=3)
        self.editor_pane.grid_rowconfigure(3, weight=0)
        self.editor_pane.grid_rowconfigure(5, weight=2)
        self.editor_pane.grid_columnconfigure(0, weight=1)

        toolbar = ctk.CTkFrame(self.editor_pane, fg_color="transparent")
        toolbar.grid(row=0, column=0, padx=12, pady=(10, 4), sticky="ew")

        ctk.CTkLabel(toolbar, text="Python Editor", font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")

        ctk.CTkButton(toolbar, text="A-", width=30, height=26, fg_color="#4A5568", command=lambda: self._change_font(-1)).pack(side="left", padx=(8, 2))
        ctk.CTkButton(toolbar, text="A+", width=30, height=26, fg_color="#4A5568", command=lambda: self._change_font(1)).pack(side="left", padx=(0, 6))

        self.check_btn = ctk.CTkButton(
            toolbar, text="Check Tests", width=100, fg_color="#2F855A", hover_color="#276749",
            command=self._run_tests
        )
        self.check_btn.pack(side="right", padx=(4, 0))

        ctk.CTkButton(
            toolbar, text="Stress Test", width=90, fg_color="#B7791F", hover_color="#975A16",
            command=self._run_stress_test
        ).pack(side="right", padx=(4, 0))

        self.run_custom_btn = ctk.CTkButton(toolbar, text="Run", width=55, command=self._run_custom)
        self.run_custom_btn.pack(side="right", padx=(4, 0))

        self.scaffold_btn = ctk.CTkButton(
            toolbar, text="Scaffold", width=72, fg_color="#4A5568", hover_color="#2D3748",
            command=self._insert_scaffold
        )
        self.scaffold_btn.pack(side="right", padx=(4, 0))

        self.reset_btn = ctk.CTkButton(
            toolbar, text="Reset", width=58, fg_color="#4A5568", hover_color="#2D3748",
            command=self._reset_code
        )
        self.reset_btn.pack(side="right")

        editor_wrap = ctk.CTkFrame(self.editor_pane, fg_color="#1A202C", corner_radius=6)
        editor_wrap.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="nsew")
        editor_wrap.grid_rowconfigure(0, weight=1)
        editor_wrap.grid_columnconfigure(1, weight=1)

        self.line_numbers = tk.Text(
            editor_wrap, width=4, padx=4, pady=6, bg="#171923", fg="#718096",
            bd=0, highlightthickness=0, state="disabled",
            font=("Consolas", self.editor_font_size), takefocus=0
        )
        self.line_numbers.grid(row=0, column=0, sticky="ns")

        self.code_editor = ctk.CTkTextbox(
            editor_wrap, font=ctk.CTkFont(family="Consolas", size=self.editor_font_size), wrap="none", undo=True
        )
        self.code_editor.grid(row=0, column=1, sticky="nsew")
        self.code_editor.bind("<Tab>", self._insert_tab_spaces)
        self.code_editor.bind("<Shift-Tab>", self._unindent_line)
        self.code_editor.bind("<BackSpace>", self._smart_backspace)
        self.code_editor.bind("<Return>", self._auto_indent_return)
        self.code_editor.bind("<Control-Return>", lambda _e: (self._run_tests(), "break")[1])
        self.code_editor.bind("<Control-r>", lambda _e: (self._run_custom(), "break")[1])
        self.code_editor.bind("<Control-R>", lambda _e: (self._run_custom(), "break")[1])
        self.code_editor.bind("<Control-Shift-Z>", self._redo_edit)
        self.code_editor.bind("<Control-Shift-z>", self._redo_edit)
        self.code_editor.bind("<Control-y>", self._redo_edit)
        self.code_editor.bind("<Control-Y>", self._redo_edit)
        self.code_editor.bind("<Control-slash>", self._toggle_comment)
        self.code_editor.bind("<Control-d>", self._duplicate_line)
        self.code_editor.bind("<Control-D>", self._duplicate_line)
        self.code_editor.bind("<Control-equal>", lambda _e: (self._change_font(1), "break")[1])
        self.code_editor.bind("<Control-minus>", lambda _e: (self._change_font(-1), "break")[1])
        self.code_editor.bind("<KeyRelease>", self._on_code_modified)
        self.code_editor.bind("<MouseWheel>", lambda _e: self.after(10, self._refresh_editor_overlays))
        self.code_editor.bind("<Configure>", lambda _e: self.after(10, self._refresh_editor_overlays))
        self._indent_guides: List[tk.Frame] = []

        ctk.CTkLabel(
            self.editor_pane, text="Custom Input (stdin) — used by 'Run Custom' & 'Trace Code':",
            font=ctk.CTkFont(size=12), text_color="#A0AEC0"
        ).grid(row=2, column=0, padx=12, pady=(0, 2), sticky="w")

        self.stdin_box = ctk.CTkTextbox(self.editor_pane, height=60, font=ctk.CTkFont(family="Consolas", size=13))
        self.stdin_box.grid(row=3, column=0, padx=12, pady=(0, 8), sticky="ew")

        console_header = ctk.CTkFrame(self.editor_pane, fg_color="transparent")
        console_header.grid(row=4, column=0, padx=12, pady=(0, 2), sticky="ew")

        ctk.CTkLabel(console_header, text="Output, Tests & Smart Review", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")

        self.next_lesson_btn = ctk.CTkButton(
            console_header, text="Next Program ->", width=130, height=26, fg_color="#3182CE",
            command=self._go_to_next_lesson
        )

        self.console_box = ctk.CTkTextbox(self.editor_pane, font=ctk.CTkFont(family="Consolas", size=13), wrap="word")
        self.console_box.grid(row=5, column=0, padx=12, pady=(0, 12), sticky="nsew")

    def _build_visualizer_tab(self) -> None:
        self.tab_viz.grid_rowconfigure(2, weight=1)
        self.tab_viz.grid_columnconfigure(0, weight=1)

        ctrl = ctk.CTkFrame(self.tab_viz, fg_color="transparent")
        ctrl.grid(row=0, column=0, padx=6, pady=6, sticky="ew")

        ctk.CTkButton(ctrl, text="Trace Code", width=95, fg_color="#2B6CB0", command=self._run_trace).pack(side="left", padx=(0, 6))
        ctk.CTkButton(ctrl, text="< Prev", width=65, command=self._trace_prev).pack(side="left", padx=2)
        ctk.CTkButton(ctrl, text="Next >", width=65, command=self._trace_next).pack(side="left", padx=2)
        self.play_btn = ctk.CTkButton(ctrl, text="Play", width=65, fg_color="#2F855A", command=self._trace_toggle_play)
        self.play_btn.pack(side="left", padx=2)

        self.viz_step_label = ctk.CTkLabel(
            self.tab_viz, text="Click 'Trace Code' to step through execution line by line.",
            font=ctk.CTkFont(family="Consolas", size=12), anchor="w", justify="left", wraplength=410
        )
        self.viz_step_label.grid(row=1, column=0, padx=8, pady=(0, 6), sticky="ew")

        self.viz_canvas = DataStructureCanvas(self.tab_viz)
        self.viz_canvas.grid(row=2, column=0, padx=6, pady=(0, 6), sticky="nsew")
        self.viz_canvas.render_state({})

    # ------------------------------------------------------------------
    # Timers, Revision & Mock Interview
    # ------------------------------------------------------------------
    def _on_stage_changed(self, stage_name: str) -> None:
        self.timer_running = False
        self.timer_btn.configure(text="Start")
        self.timer_seconds = _ROUTINE_STAGES.get(stage_name, 1200)
        self._update_timer_label()

    def _toggle_timer(self) -> None:
        self.timer_running = not self.timer_running
        self.timer_btn.configure(text="Pause" if self.timer_running else "Start")

    def _reset_timer(self) -> None:
        self._on_stage_changed(self.stage_menu.get())

    def _update_timer_label(self) -> None:
        m, s = divmod(max(0, self.timer_seconds), 60)
        self.timer_label.configure(text=f"{m:02d}:{s:02d}")

    def _tick_timers(self) -> None:
        if self.timer_running and self.timer_seconds > 0:
            self.timer_seconds -= 1
            self._update_timer_label()
            if self.timer_seconds == 0:
                self.timer_running = False
                self.timer_btn.configure(text="Done!")

        if self.mock_active and self.mock_seconds > 0:
            self.mock_seconds -= 1
            m, s = divmod(self.mock_seconds, 60)
            self.mock_status_label.configure(text=f"Mock: {m:02d}:{s:02d}")
            if self.mock_seconds == 0:
                self._end_mock_interview("Time's up! Mock interview ended — hints unlocked.")

        self.after(1000, self._tick_timers)

    def _start_revision(self) -> None:
        pool = [self.lessons_by_id[lid] for lid in self.store.completed_lessons if lid in self.lessons_by_id]
        if not pool:
            pool = LESSONS[:18]
        picked = random.choice(pool)
        self.load_lesson(picked.id)
        self.code_editor.delete("1.0", "end")
        self.code_editor.insert("1.0", picked.starter_code)
        self._set_readonly_text(
            self.console_box,
            f"Revision Mode: Rewrite {picked.title} from memory without peeking at hints!",
        )

    def _toggle_mock_interview(self) -> None:
        if self.mock_active:
            self._end_mock_interview("Mock interview exited. Hints & Solutions unlocked.")
            return
        unsolved = [l.id for l in LESSONS if l.id not in self.store.completed_lessons]
        if len(unsolved) < 3:
            unsolved = [l.id for l in LESSONS]
        self.mock_queue = random.sample(unsolved, 3)
        self.mock_active = True
        self.mock_seconds = 30 * 60
        self.mock_btn.configure(text="End Mock Interview", fg_color="#C53030")
        self.load_lesson(self.mock_queue[0])
        self._set_readonly_text(
            self.console_box,
            "Mock Interview Started (30 min, 3 problems). Hints & Solutions are locked!",
        )

    def _end_mock_interview(self, msg: str) -> None:
        self.mock_active = False
        self.mock_queue.clear()
        self.mock_status_label.configure(text="")
        self.mock_btn.configure(text="Start Mock Interview", fg_color="#805AD5")
        self._refresh_hints_box()
        self._set_readonly_text(self.console_box, msg)

    # ------------------------------------------------------------------
    # Visualizer Logic
    # ------------------------------------------------------------------
    def _run_trace(self) -> None:
        code = self.code_editor.get("1.0", "end-1c")
        stdin_text = self.stdin_box.get("1.0", "end-1c")
        res = trace_python_code(code, stdin_text=stdin_text)
        self.trace_playing = False
        self.play_btn.configure(text="Play")

        if res.error and not res.steps:
            self.trace_steps = []
            self.viz_step_label.configure(text=f"Trace Error: {res.error}")
            self.viz_canvas.render_state({})
            return

        self.trace_steps = res.steps
        self.trace_idx = 0
        self._render_trace_step()

    def _render_trace_step(self) -> None:
        if not self.trace_steps:
            return
        step = self.trace_steps[self.trace_idx]
        self.viz_step_label.configure(
            text=f"Step {self.trace_idx + 1}/{len(self.trace_steps)}  |  Line {step.line_no}: {step.code_line.strip()}"
        )
        self.viz_canvas.render_state(step.locals_repr, step_active=True, stdout=step.stdout)

    def _trace_prev(self) -> None:
        if self.trace_steps and self.trace_idx > 0:
            self.trace_idx -= 1
            self._render_trace_step()

    def _trace_next(self) -> None:
        if self.trace_steps and self.trace_idx + 1 < len(self.trace_steps):
            self.trace_idx += 1
            self._render_trace_step()
        else:
            self.trace_playing = False
            self.play_btn.configure(text="Play")

    def _trace_toggle_play(self) -> None:
        if not self.trace_steps:
            self._run_trace()
        self.trace_playing = not self.trace_playing
        self.play_btn.configure(text="Pause" if self.trace_playing else "Play")
        if self.trace_playing:
            self._trace_autoplay_step()

    def _trace_autoplay_step(self) -> None:
        if not self.trace_playing:
            return
        if self.trace_idx + 1 < len(self.trace_steps):
            self.trace_idx += 1
            self._render_trace_step()
            self.after(650, self._trace_autoplay_step)
        else:
            self.trace_playing = False
            self.play_btn.configure(text="Play")

    # ------------------------------------------------------------------
    # Sidebar & Navigation
    # ------------------------------------------------------------------
    def _sync_selectors_to_current_lesson(self) -> None:
        self.selected_phase_id = self.current_lesson.phase_id
        self.selected_topic_id = self.current_lesson.topic_id
        self.phase_menu.set(self.phases_by_id[self.selected_phase_id].title)
        self._refresh_topic_menu()
        self._render_program_list()

    def _refresh_topic_menu(self) -> None:
        topics = get_topics_for_phase(self.selected_phase_id)
        self.topic_menu.configure(values=[t.title for t in topics])
        cur = self.topics_by_id.get(self.selected_topic_id)
        if cur and cur.phase_id == self.selected_phase_id:
            self.topic_menu.set(cur.title)
        elif topics:
            self.selected_topic_id = topics[0].id
            self.topic_menu.set(topics[0].title)

    def _on_phase_selected(self, phase_title: str) -> None:
        for p in PHASES:
            if p.title == phase_title:
                self.selected_phase_id = p.id
                break
        topics = get_topics_for_phase(self.selected_phase_id)
        if topics:
            self.selected_topic_id = topics[0].id
        self.search_var.set("")
        self._refresh_topic_menu()
        self._render_program_list()

    def _on_topic_selected(self, topic_title: str) -> None:
        for t in TOPICS:
            if t.title == topic_title:
                self.selected_topic_id = t.id
                break
        self.search_var.set("")
        self._render_program_list()

    def _render_program_list(self) -> None:
        for widget in self.roadmap_scroll.winfo_children():
            widget.destroy()
        self.lesson_buttons.clear()

        diff = self.diff_filter.get()
        query = self.search_var.get().strip().lower()
        if query:
            items = [
                l for l in self.all_lessons
                if query in l.title.lower() or query in l.concept.lower()
            ]
        else:
            items = [l for l in self.all_lessons if l.topic_id == self.selected_topic_id]

        if diff != "All":
            items = [l for l in items if l.difficulty == diff]
        items = items[:45]

        done_cnt = sum(1 for l in items if l.id in self.store.completed_lessons)
        self.topic_progress_label.configure(
            text=f"Showing {len(items)} program(s)  •  {done_cnt} done"
        )

        for row_idx, lesson in enumerate(items):
            prefix = "[Done] " if lesson.id in self.store.completed_lessons else ""
            fg = "#2B6CB0" if lesson.id == self.current_lesson.id else "transparent"
            btn = ctk.CTkButton(
                self.roadmap_scroll,
                text=f"{prefix}{lesson.title}",
                anchor="w",
                height=29,
                font=ctk.CTkFont(size=12),
                fg_color=fg,
                hover_color="#2D3748",
                command=lambda lid=lesson.id: self.load_lesson(lid),
            )
            btn.grid(row=row_idx, column=0, padx=4, pady=2, sticky="ew")
            self.lesson_buttons[lesson.id] = btn

        total = len(self.all_lessons)
        done = len(self.store.completed_lessons.intersection(self.lessons_by_id.keys()))
        self.progress_label.configure(text=f"Overall: {done} / {total} programs")
        self.progress_bar.set(done / total if total else 0)

    # ------------------------------------------------------------------
    # Lesson Loading, Mastery & Notes
    # ------------------------------------------------------------------
    def load_lesson(self, lesson_id: str) -> None:
        lesson = self.lessons_by_id[lesson_id]
        self.current_lesson = lesson
        self.store.set_last_lesson(lesson_id)
        self.hints_revealed = 0
        self.solution_revealed = False
        self.trace_steps = []
        self.trace_playing = False
        self.next_lesson_btn.pack_forget()

        if not self.search_var.get().strip() and lesson.topic_id != self.selected_topic_id:
            self._sync_selectors_to_current_lesson()
        else:
            self._render_program_list()

        phase = self.phases_by_id[lesson.phase_id]
        topic = self.topics_by_id[lesson.topic_id]
        self.phase_badge.configure(text=f"{phase.title} ({phase.weeks})  •  {topic.title}")
        self.lesson_title.configure(text=lesson.title)
        self.difficulty_badge.configure(text=lesson.difficulty)

        self._set_readonly_text(self.problem_box, format_challenge(lesson))
        self._set_readonly_text(
            self.concept_box,
            f"CONCEPT\n{lesson.concept.replace('`', '')}\n\n"
            f"REAL-LIFE ANALOGY\n{lesson.real_life.replace('`', '')}\n\n"
            f"VISUAL & DRY RUN\n{lesson.visual_dry_run.replace('`', '')}",
        )
        self._refresh_hints_box()
        self._render_mastery_and_notes_tab(topic, lesson)
        self.viz_step_label.configure(text="Click 'Trace Code' to step through execution line by line.")
        self.viz_canvas.render_state({})

        code = self.store.saved_code.get(lesson.id, lesson.starter_code)
        self.code_editor.delete("1.0", "end")
        self.code_editor.insert("1.0", code)
        self._refresh_editor_overlays()

        sample_stdin = lesson.test_cases[0].stdin if lesson.test_cases else ""
        self.stdin_box.delete("1.0", "end")
        self.stdin_box.insert("1.0", sample_stdin)

        self._set_readonly_text(
            self.console_box,
            "Write your Python code above and click 'Run & Check Tests'!",
        )

    def _render_mastery_and_notes_tab(self, topic: Topic, lesson: Lesson) -> None:
        for w in self.mastery_scroll.winfo_children():
            w.destroy()
        self.mastery_vars.clear()

        ctk.CTkLabel(
            self.mastery_scroll, text=f"Personal Notes ({lesson.title}):",
            font=ctk.CTkFont(size=13, weight="bold"), text_color="#90CDF4"
        ).pack(anchor="w", padx=8, pady=(6, 2))

        self.notes_box = ctk.CTkTextbox(self.mastery_scroll, height=90, font=ctk.CTkFont(size=12))
        self.notes_box.pack(fill="x", padx=8, pady=(0, 10))
        self.notes_box.insert("1.0", self.store.get_note(lesson.id))
        self.notes_box.bind("<KeyRelease>", lambda _e: self.store.set_note(lesson.id, self.notes_box.get("1.0", "end-1c")))

        checks = self.store.get_topic_mastery(topic.id, len(MASTERY_CRITERIA))
        self.mastery_header = ctk.CTkLabel(
            self.mastery_scroll,
            text=f"Topic Mastery ({sum(checks)} / {len(MASTERY_CRITERIA)}):",
            font=ctk.CTkFont(size=13, weight="bold"), text_color="#90CDF4"
        )
        self.mastery_header.pack(anchor="w", padx=8, pady=(2, 4))

        for idx, label in enumerate(MASTERY_CRITERIA):
            var = tk.BooleanVar(value=checks[idx])
            self.mastery_vars.append(var)
            ctk.CTkCheckBox(
                self.mastery_scroll, text=label, variable=var,
                command=lambda tid=topic.id: self._on_mastery_toggled(tid)
            ).pack(anchor="w", padx=12, pady=2)

        ctk.CTkLabel(
            self.mastery_scroll, text=_CHEAT_SHEET, justify="left", anchor="w",
            font=ctk.CTkFont(family="Consolas", size=11), text_color="#CBD5E0"
        ).pack(anchor="w", padx=8, pady=(12, 8))

    def _on_mastery_toggled(self, topic_id: str) -> None:
        checks = [v.get() for v in self.mastery_vars]
        self.store.set_topic_mastery(topic_id, checks)
        self.mastery_header.configure(
            text=f"Topic Mastery ({sum(checks)} / {len(MASTERY_CRITERIA)}):"
        )

    # ------------------------------------------------------------------
    # Hints, Editor & Execution + Smart Review
    # ------------------------------------------------------------------
    def _refresh_hints_box(self) -> None:
        if self.mock_active:
            self._set_readonly_text(
                self.hints_box,
                "Mock Interview Mode is active — Hints and Solutions are locked until you end the interview.",
            )
            self.next_hint_btn.configure(state="disabled", text="Locked (Mock Mode)")
            self.show_solution_btn.configure(state="disabled")
            return

        self.show_solution_btn.configure(state="normal")
        lines = ["Mentor Rule: Try solving on your own first! Reveal hints one step at a time.\n"]
        for idx in range(self.hints_revealed):
            lines.append(f"Hint {idx + 1}: {self.current_lesson.hints[idx]}\n")
        if self.solution_revealed:
            lines.append("\n--- Reference Python Solution ---\n")
            lines.append(self.current_lesson.solution)
        self._set_readonly_text(self.hints_box, "\n".join(lines))

        total_h = len(self.current_lesson.hints)
        if self.hints_revealed < total_h:
            self.next_hint_btn.configure(
                state="normal", text=f"Reveal Hint ({self.hints_revealed + 1}/{total_h})"
            )
        else:
            self.next_hint_btn.configure(state="disabled", text="All Hints Revealed")

    def _reveal_next_hint(self) -> None:
        if not self.mock_active and self.hints_revealed < len(self.current_lesson.hints):
            self.hints_revealed += 1
            self._refresh_hints_box()

    def _reveal_solution(self) -> None:
        if not self.mock_active:
            self.solution_revealed = True
            self._refresh_hints_box()

    def _insert_tab_spaces(self, _event: tk.Event) -> str:
        self.code_editor.insert("insert", "    ")
        self._refresh_editor_overlays()
        return "break"

    def _smart_backspace(self, _event: tk.Event) -> Optional[str]:
        """Delete a full 4-space indent stop when cursor is in leading whitespace."""
        if self.code_editor.tag_ranges("sel"):
            return None
        line_start = self.code_editor.index("insert linestart")
        before = self.code_editor.get(line_start, "insert")
        if before and before.strip(" ") == "":
            remove = len(before) % 4 or 4
            self.code_editor.delete(f"insert - {remove} chars", "insert")
            self.after(5, self._refresh_editor_overlays)
            return "break"
        return None

    def _unindent_line(self, _event: tk.Event) -> str:
        """Remove up to 4 leading spaces from the current line (Shift+Tab)."""
        line_start = self.code_editor.index("insert linestart")
        line_end = self.code_editor.index("insert lineend")
        text = self.code_editor.get(line_start, line_end)
        spaces = len(text) - len(text.lstrip(" "))
        remove = min(4, spaces)
        if remove > 0:
            self.code_editor.delete(line_start, f"{line_start} + {remove} chars")
            self._update_line_numbers()
        return "break"

    def _redo_edit(self, _event: tk.Event) -> str:
        """Redo last undone edit (Ctrl+Shift+Z / Ctrl+Y)."""
        try:
            self.code_editor.edit_redo()
            self._update_line_numbers()
        except tk.TclError:
            pass
        return "break"

    def _toggle_comment(self, _event: tk.Event) -> str:
        """Toggle '# ' comment on the current line (Ctrl+/)."""
        line_start = self.code_editor.index("insert linestart")
        line_end = self.code_editor.index("insert lineend")
        text = self.code_editor.get(line_start, line_end)
        if text.lstrip().startswith("# "):
            idx = text.find("# ")
            self.code_editor.delete(f"{line_start} + {idx} chars", f"{line_start} + {idx + 2} chars")
        elif text.lstrip().startswith("#"):
            idx = text.find("#")
            self.code_editor.delete(f"{line_start} + {idx} chars", f"{line_start} + {idx + 1} chars")
        else:
            self.code_editor.insert(line_start, "# ")
        self._update_line_numbers()
        return "break"

    def _duplicate_line(self, _event: tk.Event) -> str:
        """Duplicate the current line below (Ctrl+D)."""
        line_start = self.code_editor.index("insert linestart")
        line_end = self.code_editor.index("insert lineend")
        text = self.code_editor.get(line_start, line_end)
        self.code_editor.insert(line_end, "\n" + text)
        self._update_line_numbers()
        return "break"

    def _auto_indent_return(self, _event: tk.Event) -> str:
        """Preserve indentation and add +4 spaces after a colon `:`."""
        line_start = self.code_editor.index("insert linestart")
        line_text = self.code_editor.get(line_start, "insert")
        leading = len(line_text) - len(line_text.lstrip(" "))
        extra = 4 if line_text.rstrip().endswith(":") else 0
        self.code_editor.insert("insert", "\n" + " " * (leading + extra))
        self.after(10, self._refresh_editor_overlays)
        return "break"

    def _change_font(self, delta: int) -> None:
        self.editor_font_size = max(11, min(22, self.editor_font_size + delta))
        self.code_editor.configure(font=ctk.CTkFont(family="Consolas", size=self.editor_font_size))
        self.line_numbers.configure(font=("Consolas", self.editor_font_size))
        self._refresh_editor_overlays()

    def _refresh_editor_overlays(self) -> None:
        self._update_line_numbers()
        self._update_indent_guides()

    def _update_indent_guides(self) -> None:
        """Draw subtle VS Code-style vertical indent guide lines on visible indented lines."""
        tb = self.code_editor._textbox
        used = 0
        try:
            import tkinter.font as tkfont
            fnt = tkfont.Font(font=tb.cget("font"))
            space4_w = fnt.measure("    ")
            x_pad = tb.winfo_x() + int(tb.cget("padx") or 0) + 4
        except Exception:
            return

        total_lines = int(self.code_editor.index("end-1c").split(".")[0])
        for ln in range(1, min(total_lines + 1, 120)):
            info = tb.dlineinfo(f"{ln}.0")
            if not info:
                continue
            _x, y, _w, h, _base = info
            line_txt = self.code_editor.get(f"{ln}.0", f"{ln}.0 lineend")
            if not line_txt.strip():
                continue
            leading = len(line_txt) - len(line_txt.lstrip(" "))
            levels = leading // 4
            for lvl in range(1, levels + 1):
                gx = x_pad + (lvl - 1) * space4_w
                if used >= len(self._indent_guides):
                    bar = tk.Frame(tb, width=1, bg="#2D3748")
                    self._indent_guides.append(bar)
                bar = self._indent_guides[used]
                bar.place(x=gx, y=y, width=1, height=h)
                used += 1

        for idx in range(used, len(self._indent_guides)):
            self._indent_guides[idx].place_forget()

    def _update_line_numbers(self) -> None:
        total_lines = int(self.code_editor.index("end-1c").split(".")[0])
        nums = "\n".join(str(i) for i in range(1, total_lines + 1))
        self.line_numbers.configure(state="normal")
        self.line_numbers.delete("1.0", "end")
        self.line_numbers.insert("1.0", nums)
        self.line_numbers.configure(state="disabled")

    def _on_code_modified(self, _event: tk.Event) -> None:
        self._refresh_editor_overlays()
        self.store.set_code(self.current_lesson.id, self.code_editor.get("1.0", "end-1c"))

    def _insert_scaffold(self) -> None:
        if self.mock_active:
            self._set_readonly_text(self.console_box, "Scaffold is locked during Mock Interview Mode!")
            return
        scaffold = build_scaffold(self.current_lesson)
        self.code_editor.delete("1.0", "end")
        self.code_editor.insert("1.0", scaffold)
        self._update_line_numbers()
        self.store.set_code(self.current_lesson.id, scaffold)

    def _run_stress_test(self) -> None:
        code = self.code_editor.get("1.0", "end-1c")
        results = stress_test_lesson(code, self.current_lesson)
        passed = sum(1 for r in results if r.passed)
        lines = [f"Edge-Case Stress Test: {passed} / {len(results)} passed\n"]
        for idx, r in enumerate(results, start=1):
            status = "PASS" if r.passed else "FAIL"
            lines.append(f"[{status}] Edge {idx}: {r.description}")
            if not r.passed:
                lines.append(f"  Input:    {r.stdin.replace(chr(10), ' | ')}")
                lines.append(f"  Expected: {r.expected}")
                lines.append(f"  Got:      {r.actual or '(empty)'}")
                if r.stderr:
                    lines.append(f"  Error:    {r.stderr}")
        self._set_readonly_text(self.console_box, "\n".join(lines))

    def _open_add_problem_dialog(self) -> None:
        """Open a modal dialog to create a custom practice problem."""
        dlg = ctk.CTkToplevel(self)
        dlg.title("Add Custom DSA Problem")
        dlg.geometry("520x580")
        dlg.grab_set()
        dlg.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(dlg, text="Problem Title:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=16, pady=(12, 2))
        title_entry = ctk.CTkEntry(dlg, placeholder_text="e.g. Two Sum II")
        title_entry.pack(fill="x", padx=16)

        ctk.CTkLabel(dlg, text="Difficulty:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=16, pady=(8, 2))
        diff_menu = ctk.CTkOptionMenu(dlg, values=["Beginner", "Easy", "Medium"])
        diff_menu.set("Easy")
        diff_menu.pack(anchor="w", padx=16)

        ctk.CTkLabel(dlg, text="Problem Description:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=16, pady=(8, 2))
        prob_box = ctk.CTkTextbox(dlg, height=90)
        prob_box.pack(fill="x", padx=16)

        ctk.CTkLabel(dlg, text="Starter Code:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=16, pady=(8, 2))
        start_box = ctk.CTkTextbox(dlg, height=70, font=ctk.CTkFont(family="Consolas", size=12))
        start_box.insert("1.0", "# Read input and print answer\n")
        start_box.pack(fill="x", padx=16)

        ctk.CTkLabel(dlg, text="Test Input (stdin):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=16, pady=(8, 2))
        in_box = ctk.CTkTextbox(dlg, height=55, font=ctk.CTkFont(family="Consolas", size=12))
        in_box.pack(fill="x", padx=16)

        ctk.CTkLabel(dlg, text="Expected Output (stdout):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=16, pady=(8, 2))
        out_box = ctk.CTkTextbox(dlg, height=55, font=ctk.CTkFont(family="Consolas", size=12))
        out_box.pack(fill="x", padx=16)

        err_lbl = ctk.CTkLabel(dlg, text="", text_color="#FC8181")
        err_lbl.pack(anchor="w", padx=16, pady=(4, 0))

        def _save_custom() -> None:
            t = title_entry.get().strip()
            p = prob_box.get("1.0", "end-1c").strip()
            exp = out_box.get("1.0", "end-1c").strip()
            if not t or not p or not exp:
                err_lbl.configure(text="Title, Description, and Expected Output are required.")
                return
            lesson = self.custom_store.add_problem(
                title=t,
                difficulty=diff_menu.get(),
                problem=p,
                starter_code=start_box.get("1.0", "end-1c"),
                stdin_text=in_box.get("1.0", "end-1c"),
                expected_text=exp,
            )
            self.all_lessons.append(lesson)
            self.lessons_by_id[lesson.id] = lesson
            self.load_lesson(lesson.id)
            dlg.destroy()

        ctk.CTkButton(dlg, text="Save Problem", fg_color="#2F855A", command=_save_custom).pack(pady=12)

    def _open_options_dialog(self) -> None:
        """Open Settings/Options dialog for GitHub repo, theme, daily goal, and auto-push."""
        dlg = ctk.CTkToplevel(self)
        dlg.title("Options & GitHub Setup")
        dlg.geometry("500x470")
        dlg.grab_set()

        ctk.CTkLabel(dlg, text="GitHub & Learning Options", font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w", padx=16, pady=(14, 8))

        ctk.CTkLabel(dlg, text="GitHub Username:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=16, pady=(4, 2))
        user_entry = ctk.CTkEntry(dlg, placeholder_text="e.g. your-username")
        user_entry.insert(0, self.store.github_username)
        user_entry.pack(fill="x", padx=16)

        ctk.CTkLabel(dlg, text="Git Email (for commits):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=16, pady=(8, 2))
        email_entry = ctk.CTkEntry(dlg, placeholder_text="e.g. you@example.com")
        email_entry.insert(0, self.store.git_email)
        email_entry.pack(fill="x", padx=16)

        ctk.CTkLabel(dlg, text="GitHub Portfolio Repo URL (.git):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=16, pady=(8, 2))
        repo_entry = ctk.CTkEntry(dlg, placeholder_text="https://github.com/username/dsa-portfolio.git")
        repo_entry.insert(0, self.store.github_repo_url)
        repo_entry.pack(fill="x", padx=16)

        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(12, 4))

        ctk.CTkLabel(row, text="Theme:").pack(side="left", padx=(0, 6))
        theme_menu = ctk.CTkOptionMenu(row, values=["dark", "light", "system"], width=100)
        theme_menu.set(self.store.theme)
        theme_menu.pack(side="left", padx=(0, 16))

        ctk.CTkLabel(row, text="Daily Goal:").pack(side="left", padx=(0, 6))
        goal_entry = ctk.CTkEntry(row, width=55)
        goal_entry.insert(0, str(self.store.daily_goal))
        goal_entry.pack(side="left")

        ap_var = tk.BooleanVar(value=self.store.auto_push_enabled)
        ctk.CTkCheckBox(dlg, text="Auto-Push solved programs to GitHub after tests pass", variable=ap_var).pack(anchor="w", padx=16, pady=(10, 4))

        status_lbl = ctk.CTkLabel(dlg, text="", wraplength=460, justify="left")
        status_lbl.pack(anchor="w", padx=16, pady=(6, 4))

        def _save_options() -> None:
            try:
                goal_val = int(goal_entry.get().strip() or "3")
            except ValueError:
                goal_val = 3
            self.store.update_settings(
                github_username=user_entry.get(),
                github_repo_url=repo_entry.get(),
                git_email=email_entry.get(),
                theme=theme_menu.get(),
                daily_goal=goal_val,
                auto_push_enabled=ap_var.get(),
            )
            self.auto_push_var.set(ap_var.get())
            ctk.set_appearance_mode(self.store.theme)

            if self.store.github_repo_url:
                status_lbl.configure(text="Connecting to GitHub repository...", text_color="#90CDF4")
                dlg.update_idletasks()
                ok, msg = configure_github_remote(
                    self.store.github_repo_url, self.store.github_username, self.store.git_email
                )
                status_lbl.configure(text=msg, text_color="#68D391" if ok else "#FC8181")
                if ok:
                    self.after(900, dlg.destroy)
            else:
                dlg.destroy()

        ctk.CTkButton(dlg, text="Save & Connect Repo", fg_color="#2F855A", command=_save_options).pack(pady=10)

    def _export_portfolio(self) -> None:
        count, out_dir = export_portfolio(self.store)
        self._set_readonly_text(
            self.console_box,
            f"Exported {count} solved program(s) + README.md to:\n{out_dir}",
        )

    def _trigger_auto_push(self, lesson_title: str) -> None:
        msg = f"Solve {lesson_title}"

        def _worker() -> None:
            ok, status = auto_push_to_github(self.store, msg)
            prefix = "[GitHub]" if ok else "[GitHub Warning]"
            self.after(0, lambda: self._append_console(f"\n{prefix} {status}"))

        threading.Thread(target=_worker, daemon=True).start()

    def _append_console(self, extra: str) -> None:
        self.console_box.configure(state="normal")
        self.console_box.insert("end", extra)
        self.console_box.configure(state="disabled")

    def _reset_code(self) -> None:
        self.code_editor.delete("1.0", "end")
        self.code_editor.insert("1.0", self.current_lesson.starter_code)
        self._update_line_numbers()
        self.store.set_code(self.current_lesson.id, self.current_lesson.starter_code)

    def _run_custom(self) -> None:
        code = self.code_editor.get("1.0", "end-1c")
        stdin_text = self.stdin_box.get("1.0", "end-1c")
        res = run_python_code(code, stdin_text=stdin_text)

        parts = ["=== Custom Run Output ==="]
        parts.append(res.stdout.rstrip() if res.stdout else "(no stdout output)")
        if res.stderr:
            parts.append(f"\n--- Error ---\n{res.stderr.strip()}")
        if res.mentor_tip:
            parts.append(f"\n{res.mentor_tip}")
        self._set_readonly_text(self.console_box, "\n".join(parts))

    def _run_tests(self) -> None:
        code = self.code_editor.get("1.0", "end-1c")
        self.store.set_code(self.current_lesson.id, code)
        results = evaluate_test_cases(code, self.current_lesson.test_cases)

        passed_count = sum(1 for r in results if r.passed)
        total = len(results)
        lines = [f"Test Results: {passed_count} / {total} passed\n"]

        for idx, r in enumerate(results, start=1):
            status = "PASS" if r.passed else "FAIL"
            lines.append(f"[{status}] Test {idx}: {r.description}")
            if not r.passed:
                lines.append(f"  Input:    {r.stdin.replace(chr(10), ' | ')}")
                lines.append(f"  Expected: {r.expected}")
                lines.append(f"  Got:      {r.actual or '(empty)'}")
                if r.stderr:
                    lines.append(f"  Error:    {r.stderr}")
                if r.mentor_tip:
                    lines.append(f"  {r.mentor_tip}")

        if passed_count == total and total > 0:
            self.store.mark_completed(self.current_lesson.id)
            self._render_program_list()
            lines.append("\nAwesome work! All test cases passed. Program marked complete!")
            self.next_lesson_btn.pack(side="right")
            if self.auto_push_var.get():
                lines.append("GitHub Auto-Push: Pushing solved program in background...")
                self._trigger_auto_push(self.current_lesson.title)

        review_notes = review_code(code, self.current_lesson)
        lines.append("\n--- Smart Mentor Code Review ---")
        for note in review_notes:
            lines.append(f"• {note}")

        self._set_readonly_text(self.console_box, "\n".join(lines))

    def _go_to_next_lesson(self) -> None:
        if self.mock_active and self.current_lesson.id in self.mock_queue:
            idx = self.mock_queue.index(self.current_lesson.id)
            if idx + 1 < len(self.mock_queue):
                self.load_lesson(self.mock_queue[idx + 1])
            else:
                self._end_mock_interview("All 3 Mock Interview problems completed! Great job!")
            return

        ids = [l.id for l in LESSONS]
        idx = ids.index(self.current_lesson.id)
        if idx + 1 < len(ids):
            self.load_lesson(ids[idx + 1])

    @staticmethod
    def _set_readonly_text(widget: ctk.CTkTextbox, text: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")
