let pyodide = null;
let curriculum = null;
let currentLesson = null;
let hintsRevealed = 0;
let solutionRevealed = false;

let authToken = localStorage.getItem("dsa_token") || "";
let userEmail = localStorage.getItem("dsa_email") || "";
let isPro = localStorage.getItem("dsa_pro") === "1";
let completedSet = new Set(JSON.parse(localStorage.getItem("dsa_completed") || "[]"));
let savedCode = JSON.parse(localStorage.getItem("dsa_code") || "{}");

const $ = (id) => document.getElementById(id);

async function initPyodideRuntime() {
  try {
    pyodide = await loadPyodide();
    $("py-status").textContent = "Python Ready (Browser)";
    $("py-status").className = "badge badge-ok";
    if ($("console-output").textContent.startsWith("Loading Python")) {
      $("console-output").textContent = "Ready! Write your Python code and click 'Check Tests'.";
    }
  } catch (err) {
    $("py-status").textContent = "Pyodide Failed";
    $("console-output").textContent = "Could not load Pyodide WebAssembly: " + err;
  }
}

async function fetchCurriculum() {
  const headers = authToken ? { Authorization: `Bearer ${authToken}` } : {};
  const res = await fetch("/api/curriculum", { headers });
  curriculum = await res.json();
  populateSelectors();
  if (!currentLesson) {
    const start = curriculum.lessons.find((l) => l.id === "p_019") || curriculum.lessons[0];
    selectLesson(start.id);
  } else {
    selectLesson(currentLesson.id);
  }
}

async function syncFromServer() {
  if (!authToken) return;
  const res = await fetch("/api/progress", { headers: { Authorization: `Bearer ${authToken}` } });
  if (!res.ok) {
    authToken = "";
    localStorage.removeItem("dsa_token");
    return;
  }
  const data = await res.json();
  userEmail = data.email;
  isPro = data.is_pro;
  completedSet = new Set(data.completed_lessons);
  savedCode = data.saved_code;
  updateAuthUI();
}

function updateAuthUI() {
  $("btn-auth").textContent = authToken ? userEmail.split("@")[0] : "Sign In";
  $("btn-auth").disabled = Boolean(authToken);
  $("btn-logout").classList.toggle("hidden", !authToken);
  $("plan-badge").textContent = isPro ? "PRO PLAN" : "FREE TIER";
  $("plan-badge").className = isPro ? "badge badge-pro" : "badge badge-free";
  $("btn-upgrade").classList.toggle("hidden", isPro);
  updateOverallProgress();
}

function updateOverallProgress() {
  if (!curriculum) return;
  $("overall-progress").textContent = `${completedSet.size} / ${curriculum.lessons.length} solved`;
}

function populateSelectors() {
  const pSel = $("phase-select");
  pSel.innerHTML = curriculum.phases
    .map((p) => `<option value="${p.id}">${p.title}</option>`)
    .join("");
  pSel.onchange = () => {
    populateTopics();
    renderProgramList();
  };
  $("topic-select").onchange = renderProgramList;
  $("diff-select").onchange = renderProgramList;
  $("search-input").oninput = renderProgramList;
  populateTopics();
}

function populateTopics() {
  const pid = $("phase-select").value;
  const topics = curriculum.topics.filter((t) => t.phase_id === pid);
  $("topic-select").innerHTML = topics.map((t) => `<option value="${t.id}">${t.title}</option>`).join("");
}

function renderProgramList() {
  const q = $("search-input").value.trim().toLowerCase();
  const diff = $("diff-select").value;
  const tid = $("topic-select").value;
  let items = q
    ? curriculum.lessons.filter((l) => l.title.toLowerCase().includes(q) || l.concept.toLowerCase().includes(q))
    : curriculum.lessons.filter((l) => l.topic_id === tid);
  if (diff !== "All") items = items.filter((l) => l.difficulty === diff);

  $("program-list").innerHTML = items
    .slice(0, 45)
    .map((l) => {
      const done = completedSet.has(l.id) ? "[Done] " : "";
      const lock = l.locked ? "[PRO] " : "";
      const active = currentLesson && currentLesson.id === l.id ? "active" : "";
      return `<button class="prog-btn ${active}" data-id="${l.id}">${lock}${done}${l.title}</button>`;
    })
    .join("");

  document.querySelectorAll(".prog-btn").forEach((btn) => {
    btn.onclick = () => selectLesson(btn.dataset.id);
  });
}

function selectLesson(id) {
  const l = curriculum.lessons.find((x) => x.id === id);
  if (!l) return;
  if (l.locked) {
    $("upgrade-modal").classList.remove("hidden");
    return;
  }
  currentLesson = l;
  $("phase-select").value = l.phase_id;
  populateTopics();
  $("topic-select").value = l.topic_id;
  renderProgramList();

  const phase = curriculum.phases.find((p) => p.id === l.phase_id);
  const topic = curriculum.topics.find((t) => t.id === l.topic_id);
  $("lesson-meta").textContent = `${phase.title} • ${topic.title}`;
  $("lesson-title").textContent = l.title;
  $("lesson-diff").textContent = l.difficulty;
  $("problem-text").textContent = l.problem;
  $("concept-text").textContent = `CONCEPT\n${l.concept}\n\nREAL-LIFE ANALOGY\n${l.real_life}\n\nVISUAL & DRY RUN\n${l.visual_dry_run}`;

  hintsRevealed = 0;
  solutionRevealed = false;
  renderHints();

  $("code-editor").value = savedCode[l.id] ?? l.starter_code;
  $("stdin-input").value = l.test_cases[0] ? l.test_cases[0].stdin : "";
  $("btn-next-lesson").classList.add("hidden");
}

function renderHints() {
  const lines = ["Mentor Rule: Try solving on your own first!\n"];
  for (let i = 0; i < hintsRevealed; i++) lines.push(`Hint ${i + 1}: ${currentLesson.hints[i]}\n`);
  if (solutionRevealed) lines.push(`\n--- Reference Solution ---\n${currentLesson.solution}`);
  $("hints-text").textContent = lines.join("\n");
  $("btn-next-hint").disabled = hintsRevealed >= currentLesson.hints.length;
}

async function runPythonInBrowser(code, stdinText) {
  if (!pyodide) return { stdout: "", error: "Pyodide is still loading..." };
  const driver = `
import builtins, io, sys, traceback
_lines = iter(${JSON.stringify(stdinText)}.splitlines())
def _fake_input(prompt=""):
    try:
        return next(_lines)
    except StopIteration:
        raise EOFError("EOF when reading a line")
builtins.input = _fake_input
_out = io.StringIO()
sys.stdout = _out
_err = ""
try:
    exec(compile(${JSON.stringify(code)}, "<user_code>", "exec"), {"__name__": "__main__"})
except Exception:
    _err = traceback.format_exc()
_out.getvalue(), _err
`;
  const res = await pyodide.runPythonAsync(driver);
  const [stdout, error] = res.toJs();
  return { stdout: stdout.trim(), error: error.trim() };
}

async function persistProgress(lessonId, code, completed) {
  savedCode[lessonId] = code;
  if (completed) completedSet.add(lessonId);
  localStorage.setItem("dsa_code", JSON.stringify(savedCode));
  localStorage.setItem("dsa_completed", JSON.stringify([...completedSet]));
  updateOverallProgress();
  renderProgramList();
  if (authToken) {
    await fetch("/api/progress/save", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
      body: JSON.stringify({ lesson_id: lessonId, code, completed }),
    });
  }
}

$("btn-run").onclick = async () => {
  const res = await runPythonInBrowser($("code-editor").value, $("stdin-input").value);
  $("console-output").textContent = res.error ? `Error:\n${res.error}` : (res.stdout || "(no output)");
};

$("btn-check").onclick = async () => {
  const code = $("code-editor").value;
  let passed = 0;
  const out = [];
  for (let i = 0; i < currentLesson.test_cases.length; i++) {
    const tc = currentLesson.test_cases[i];
    const res = await runPythonInBrowser(code, tc.stdin);
    const normActual = res.stdout.replace(/\r\n/g, "\n").trim();
    const normExp = tc.expected.replace(/\r\n/g, "\n").trim();
    const ok = !res.error && normActual === normExp;
    if (ok) passed++;
    out.push(`[${ok ? "PASS" : "FAIL"}] Test ${i + 1}: ${tc.description}`);
    if (!ok) {
      out.push(`  Expected: ${normExp}`);
      out.push(`  Got:      ${normActual || "(empty)"}`);
      if (res.error) out.push(`  Error:    ${res.error}`);
    }
  }
  const allPassed = passed === currentLesson.test_cases.length && passed > 0;
  if (allPassed) {
    out.unshift(`Test Results: ${passed} / ${currentLesson.test_cases.length} passed\n`);
    out.push("\nAwesome work! Program marked complete!");
    $("btn-next-lesson").classList.remove("hidden");
  } else {
    out.unshift(`Test Results: ${passed} / ${currentLesson.test_cases.length} passed\n`);
  }

  await persistProgress(currentLesson.id, code, allPassed);
  const revRes = await fetch("/api/review", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lesson_id: currentLesson.id, code }),
  });
  const rev = await revRes.json();
  out.push("\n--- Smart Mentor Review ---");
  rev.notes.forEach((n) => out.push(`• ${n}`));
  $("console-output").textContent = out.join("\n");
};

$("btn-scaffold").onclick = async () => {
  const res = await fetch("/api/scaffold", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lesson_id: currentLesson.id, code: "" }),
  });
  const data = await res.json();
  $("code-editor").value = data.scaffold;
};

$("btn-reset").onclick = () => {
  $("code-editor").value = currentLesson.starter_code;
};

$("btn-next-hint").onclick = () => {
  if (hintsRevealed < currentLesson.hints.length) hintsRevealed++;
  renderHints();
};

$("btn-show-sol").onclick = () => {
  solutionRevealed = true;
  renderHints();
};

$("btn-next-lesson").onclick = () => {
  const idx = curriculum.lessons.findIndex((l) => l.id === currentLesson.id);
  if (idx + 1 < curriculum.lessons.length) selectLesson(curriculum.lessons[idx + 1].id);
};

document.querySelectorAll(".tab").forEach((t) => {
  t.onclick = () => {
    document.querySelectorAll(".tab, .tab-content").forEach((el) => el.classList.remove("active"));
    t.classList.add("active");
    $(`tab-${t.dataset.tab}`).classList.add("active");
  };
});

$("code-editor").addEventListener("keydown", (e) => {
  if (e.key === "Tab") {
    e.preventDefault();
    document.execCommand("insertText", false, "    ");
  } else if (e.key === "Enter") {
    e.preventDefault();
    const ta = e.target;
    const pos = ta.selectionStart;
    const lineStart = ta.value.lastIndexOf("\n", pos - 1) + 1;
    const currentLine = ta.value.slice(lineStart, pos);
    const leading = currentLine.match(/^ */)[0].length;
    const extra = currentLine.trimEnd().endsWith(":") ? 4 : 0;
    document.execCommand("insertText", false, "\n" + " ".repeat(leading + extra));
  } else if (e.ctrlKey && e.key === "Enter") {
    e.preventDefault();
    $("btn-check").click();
  }
});

// Auth & Upgrade modals
$("btn-auth").onclick = () => $("auth-modal").classList.remove("hidden");
$("btn-auth-close").onclick = () => $("auth-modal").classList.add("hidden");
$("btn-upgrade").onclick = () => $("upgrade-modal").classList.remove("hidden");
$("btn-upgrade-close").onclick = () => $("upgrade-modal").classList.add("hidden");

$("btn-logout").onclick = async () => {
  if (authToken) {
    await fetch("/api/auth/logout", {
      method: "POST",
      headers: { Authorization: `Bearer ${authToken}` },
    });
  }
  authToken = "";
  userEmail = "";
  isPro = false;
  completedSet = new Set();
  savedCode = {};
  localStorage.removeItem("dsa_token");
  localStorage.removeItem("dsa_email");
  localStorage.removeItem("dsa_pro");
  localStorage.removeItem("dsa_completed");
  localStorage.removeItem("dsa_code");
  updateAuthUI();
  currentLesson = null;
  await fetchCurriculum();
};

async function submitAuth(endpoint) {
  const email = $("auth-email").value.trim();
  const password = $("auth-pass").value;
  const res = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await res.json();
  if (!res.ok) {
    $("auth-error").textContent = data.detail || "Auth failed";
    return;
  }
  authToken = data.token;
  userEmail = data.email;
  isPro = data.is_pro;
  localStorage.setItem("dsa_token", authToken);
  localStorage.setItem("dsa_email", userEmail);
  localStorage.setItem("dsa_pro", isPro ? "1" : "0");
  $("auth-modal").classList.add("hidden");
  await syncFromServer();
  await fetchCurriculum();
}

$("btn-login-submit").onclick = () => submitAuth("/api/auth/login");
$("btn-reg-submit").onclick = () => submitAuth("/api/auth/register");

$("btn-activate-pro").onclick = async () => {
  if (!authToken) {
    $("upgrade-msg").textContent = "Please sign in first (click Sign In) to activate Pro.";
    return;
  }
  const res = await fetch("/api/upgrade", {
    method: "POST",
    headers: { Authorization: `Bearer ${authToken}` },
  });
  if (res.ok) {
    isPro = true;
    localStorage.setItem("dsa_pro", "1");
    $("upgrade-modal").classList.add("hidden");
    updateAuthUI();
    await fetchCurriculum();
  }
};

(async () => {
  await syncFromServer();
  updateAuthUI();
  await fetchCurriculum();
  initPyodideRuntime();
})();
