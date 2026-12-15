let pyodide = null;
let monacoEditor = null;
let curriculum = null;
let currentLesson = null;
let hintsRevealed = 0;
let solutionRevealed = false;

let authToken = localStorage.getItem("dsa_token") || "";
let userEmail = localStorage.getItem("dsa_email") || "";
let isPro = localStorage.getItem("dsa_pro") === "1";
let completedSet = new Set(JSON.parse(localStorage.getItem("dsa_completed") || "[]"));
let savedCode = JSON.parse(localStorage.getItem("dsa_code") || "{}");
let activityMap = JSON.parse(localStorage.getItem("dsa_activity") || "{}");
let dailyGoal = 3;
let githubConnected = false;

let traceSteps = [];
let traceIdx = 0;
let tracePlaying = false;

const $ = (id) => document.getElementById(id);

function getEditorCode() {
  return monacoEditor ? monacoEditor.getValue() : $("code-editor-fallback").value;
}

function setEditorCode(val) {
  if (monacoEditor) monacoEditor.setValue(val);
  else $("code-editor-fallback").value = val;
}

function initMonacoEditor() {
  if (typeof require === "undefined") {
    $("editor-container").classList.add("hidden");
    $("code-editor-fallback").classList.remove("hidden");
    return;
  }
  require.config({ paths: { vs: "https://cdn.jsdelivr.net/npm/monaco-editor@0.52.2/min/vs" } });
  require(["vs/editor/editor.main"], () => {
    monacoEditor = monaco.editor.create($("editor-container"), {
      value: currentLesson ? (savedCode[currentLesson.id] ?? currentLesson.starter_code) : "",
      language: "python",
      theme: "vs-dark",
      automaticLayout: true,
      minimap: { enabled: false },
      fontSize: 14,
      tabSize: 4,
      insertSpaces: true,
      useTabStops: true,
      guides: { indentation: true, bracketPairs: true },
    });
    monacoEditor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => $("btn-check").click());
    monacoEditor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyR, () => $("btn-run").click());
    monacoEditor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyMod.Shift | monaco.KeyCode.KeyZ, () => {
      monacoEditor.trigger("keyboard", "redo", null);
    });
    monacoEditor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyD, () => {
      monacoEditor.trigger("keyboard", "editor.action.copyLinesDownAction", null);
    });
  });
}

async function initPyodideRuntime() {
  try {
    pyodide = await loadPyodide();
    $("py-status").textContent = "Python Ready";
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
    $("auth-error").textContent = "Session expired or signed in on another device.";
    $("auth-modal").classList.remove("hidden");
    return;
  }
  const data = await res.json();
  userEmail = data.email;
  isPro = data.is_pro;
  completedSet = new Set(data.completed_lessons);
  savedCode = data.saved_code;
  activityMap = data.activity || {};
  dailyGoal = data.daily_goal || 3;
  githubConnected = Boolean(data.github_connected);
  updateAuthUI(data.today_count, data.streak);
}

function todayKey() {
  return new Date().toISOString().slice(0, 10);
}

function updateAuthUI(todayCount = null, streak = null) {
  $("btn-auth").textContent = authToken ? userEmail.split("@")[0] : "Sign In";
  $("btn-auth").disabled = Boolean(authToken);
  $("btn-logout").classList.toggle("hidden", !authToken);
  $("plan-badge").textContent = isPro ? "PRO PLAN" : "FREE TIER";
  $("plan-badge").className = isPro ? "badge badge-pro" : "badge badge-free";
  $("btn-upgrade").classList.toggle("hidden", isPro);
  $("btn-github").textContent = githubConnected ? "GitHub Connected" : "Connect GitHub";

  const tc = todayCount !== null ? todayCount : (activityMap[todayKey()] || 0);
  const st = streak !== null ? streak : 0;
  $("streak-badge").textContent = `Today: ${tc}/${dailyGoal} • Streak: ${st}d`;
  renderHeatmap();
  updateOverallProgress();
}

function renderHeatmap() {
  const grid = $("heatmap-grid");
  if (!grid) return;
  const cells = [];
  const now = new Date();
  for (let i = 83; i >= 0; i--) {
    const d = new Date(now);
    d.setDate(now.getDate() - i);
    const key = d.toISOString().slice(0, 10);
    const cnt = activityMap[key] || 0;
    const cls = cnt >= 3 ? "heat-3" : cnt === 2 ? "heat-2" : cnt === 1 ? "heat-1" : "";
    cells.push(`<div class="heat-cell ${cls}" title="${key}: ${cnt} solved"></div>`);
  }
  grid.innerHTML = cells.join("");
}

function updateOverallProgress() {
  if (!curriculum) return;
  $("overall-progress").textContent = `${completedSet.size} / ${curriculum.lessons.length} solved`;
}

function populateSelectors() {
  const pSel = $("phase-select");
  pSel.innerHTML = curriculum.phases.map((p) => `<option value="${p.id}">${p.title}</option>`).join("");
  pSel.onchange = () => { populateTopics(); renderProgramList(); };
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

  $("program-list").innerHTML = items.slice(0, 45).map((l) => {
    const done = completedSet.has(l.id) ? "[Done] " : "";
    const lock = l.locked ? "[PRO] " : "";
    const active = currentLesson && currentLesson.id === l.id ? "active" : "";
    return `<button class="prog-btn ${active}" data-id="${l.id}">${lock}${done}${l.title}</button>`;
  }).join("");

  document.querySelectorAll(".prog-btn").forEach((btn) => {
    btn.onclick = () => selectLesson(btn.dataset.id);
  });
}

function selectLesson(id) {
  const l = curriculum.lessons.find((x) => x.id === id);
  if (!l) return;
  if (l.locked) {
    if (!authToken) {
      $("auth-error").textContent = "Please sign in with an approved email to continue.";
      $("auth-modal").classList.remove("hidden");
    } else {
      $("upgrade-modal").classList.remove("hidden");
    }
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
  setEditorCode(savedCode[l.id] ?? l.starter_code);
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
    try: return next(_lines)
    except StopIteration: raise EOFError("EOF when reading a line")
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

// ---- Visualizer in Pyodide ----
$("btn-trace").onclick = async () => {
  if (!pyodide) return;
  const code = getEditorCode();
  const stdinText = $("stdin-input").value;
  const driver = `
import builtins, io, json, sys
_lines_in = iter(${JSON.stringify(stdinText)}.splitlines())
builtins.input = lambda p="": next(_lines_in)
_src_lines = ${JSON.stringify(code)}.splitlines()
_steps = []
def _ser(v, d=0):
    if d > 2: return repr(v)
    if v is None or isinstance(v, (bool, int, float, str)): return v
    if isinstance(v, (list, tuple)): return [_ser(x, d+1) for x in v[:12]]
    if isinstance(v, dict): return {str(k): _ser(val, d+1) for k, val in list(v.items())[:10]}
    return repr(v)
def _tr(frame, event, arg):
    if frame.f_code.co_filename != "<user_code>": return None
    if event in ("line", "return") and len(_steps) < 200:
        ln = frame.f_lineno
        src = "(end of program)" if event == "return" else (_src_lines[ln-1] if 1 <= ln <= len(_src_lines) else "")
        loc = {k: _ser(v) for k, v in frame.f_locals.items() if not k.startswith("__") and not callable(v) and not isinstance(v, type)}
        _steps.append({"line": ln, "code": src, "locals": loc, "stdout": _out.getvalue()})
    return _tr
_out = io.StringIO()
sys.stdout = _out
_err = ""
try:
    c = compile(${JSON.stringify(code)}, "<user_code>", "exec")
    sys.settrace(_tr)
    exec(c, {"__name__": "__main__"})
except Exception as e:
    _err = f"{type(e).__name__}: {e}"
finally:
    sys.settrace(None)
json.dumps({"steps": _steps, "error": _err})
`;
  const raw = await pyodide.runPythonAsync(driver);
  const parsed = JSON.parse(raw);
  traceSteps = parsed.steps || [];
  traceIdx = 0;
  tracePlaying = false;
  if (parsed.error && !traceSteps.length) {
    $("viz-step-label").textContent = "Trace Error: " + parsed.error;
  }
  renderTraceCanvas();
};

function renderTraceCanvas() {
  const canvas = $("viz-canvas");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!traceSteps.length) {
    $("viz-step-label").textContent = "No trace steps captured.";
    return;
  }
  const st = traceSteps[traceIdx];
  $("viz-step-label").textContent = `Step ${traceIdx + 1}/${traceSteps.length} | Line ${st.line}: ${st.code.trim()}`;

  let y = 24;
  const ptrNames = new Set(["i", "j", "k", "l", "r", "left", "right", "lo", "hi", "mid", "w"]);
  const ptrs = {};
  for (const [k, v] of Object.entries(st.locals)) {
    if (ptrNames.has(k) && typeof v === "number") ptrs[k] = v;
  }
  for (const [k, v] of Object.entries(st.locals)) {
    if (Array.isArray(v)) {
      ctx.fillStyle = "#93c5fd";
      ctx.font = "bold 12px Consolas";
      ctx.fillText(`${k}:`, 14, y);
      y += 10;
      v.slice(0, 8).forEach((item, idx) => {
        const x = 14 + idx * 48;
        ctx.fillStyle = "#1e293b";
        ctx.strokeStyle = "#3b82f6";
        ctx.fillRect(x, y, 42, 28);
        ctx.strokeRect(x, y, 42, 28);
        ctx.fillStyle = "#f8fafc";
        ctx.fillText(String(item).slice(0, 5), x + 8, y + 18);
        ctx.fillStyle = "#94a3b8";
        ctx.fillText(String(idx), x + 16, y + 40);
        const matched = Object.entries(ptrs).filter(([, pv]) => pv === idx).map(([pk]) => pk);
        if (matched.length) {
          ctx.fillStyle = "#4ade80";
          ctx.fillText("^" + matched.join(","), x + 6, y + 54);
        }
      });
      y += 72;
    }
  }
  const scalars = Object.entries(st.locals)
    .filter(([, v]) => !Array.isArray(v))
    .map(([k, v]) => `${k}=${JSON.stringify(v)}`);
  if (scalars.length) {
    ctx.fillStyle = "#e2e8f0";
    ctx.font = "12px Consolas";
    ctx.fillText("Vars: " + scalars.join(" | "), 14, y + 10, canvas.width - 28);
    y += 26;
  } else if (!Object.values(st.locals).some((v) => Array.isArray(v))) {
    ctx.fillStyle = "#94a3b8";
    ctx.font = "12px Consolas";
    ctx.fillText("(No variables yet — click 'Next >' to step forward)", 14, y + 10);
    y += 26;
  }
  if (st.stdout && st.stdout.trim()) {
    ctx.fillStyle = "#4ade80";
    ctx.font = "12px Consolas";
    ctx.fillText("Output: " + st.stdout.trim(), 14, y + 10, canvas.width - 28);
  }
}

$("btn-trace-prev").onclick = () => { if (traceIdx > 0) { traceIdx--; renderTraceCanvas(); } };
$("btn-trace-next").onclick = () => { if (traceIdx + 1 < traceSteps.length) { traceIdx++; renderTraceCanvas(); } };
$("btn-trace-play").onclick = () => {
  tracePlaying = !tracePlaying;
  if (tracePlaying) {
    const step = () => {
      if (!tracePlaying || traceIdx + 1 >= traceSteps.length) { tracePlaying = false; return; }
      traceIdx++; renderTraceCanvas(); setTimeout(step, 550);
    };
    step();
  }
};

async function persistProgress(lessonId, code, completed) {
  const wasNew = completed && !completedSet.has(lessonId);
  savedCode[lessonId] = code;
  if (completed) completedSet.add(lessonId);
  if (wasNew) activityMap[todayKey()] = (activityMap[todayKey()] || 0) + 1;
  localStorage.setItem("dsa_code", JSON.stringify(savedCode));
  localStorage.setItem("dsa_completed", JSON.stringify([...completedSet]));
  localStorage.setItem("dsa_activity", JSON.stringify(activityMap));

  if (authToken) {
    const res = await fetch("/api/progress/save", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
      body: JSON.stringify({ lesson_id: lessonId, code, completed }),
    });
    if (res.ok) {
      const d = await res.json();
      activityMap = d.activity || activityMap;
      updateAuthUI(d.today_count, d.streak);
    }
  } else {
    updateAuthUI();
  }
  renderProgramList();
}

$("btn-run").onclick = async () => {
  const res = await runPythonInBrowser(getEditorCode(), $("stdin-input").value);
  $("console-output").textContent = res.error ? `Error:\n${res.error}` : (res.stdout || "(no output)");
};

$("btn-check").onclick = async () => {
  const code = getEditorCode();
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
  out.unshift(`Test Results: ${passed} / ${currentLesson.test_cases.length} passed\n`);
  if (allPassed) {
    out.push("\nAwesome work! Program marked complete!");
    $("btn-next-lesson").classList.remove("hidden");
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

  if (allPassed && authToken && githubConnected) {
    const ghRes = await fetch("/api/github/push", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
      body: JSON.stringify({ lesson_id: currentLesson.id, code }),
    });
    if (ghRes.ok) {
      const ghData = await ghRes.json();
      out.push(`\n[GitHub] Auto-pushed to ${ghData.path}`);
    }
  }
  $("console-output").textContent = out.join("\n");
};

$("btn-scaffold").onclick = async () => {
  const res = await fetch("/api/scaffold", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lesson_id: currentLesson.id, code: "" }),
  });
  const data = await res.json();
  setEditorCode(data.scaffold);
};

$("btn-reset").onclick = () => setEditorCode(currentLesson.starter_code);
$("btn-next-hint").onclick = () => { if (hintsRevealed < currentLesson.hints.length) hintsRevealed++; renderHints(); };
$("btn-show-sol").onclick = () => { solutionRevealed = true; renderHints(); };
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

// Modals
$("btn-auth").onclick = async () => {
  try {
    const cfg = await (await fetch("/api/auth/config")).json();
    $("btn-google-login").classList.toggle("hidden", !cfg.google_enabled);
  } catch {}
  $("auth-modal").classList.remove("hidden");
};
$("btn-google-login").onclick = () => { window.location.href = "/api/auth/google/login"; };
$("btn-auth-close").onclick = () => $("auth-modal").classList.add("hidden");
$("btn-upgrade").onclick = () => $("upgrade-modal").classList.remove("hidden");
$("btn-upgrade-close").onclick = () => $("upgrade-modal").classList.add("hidden");
$("btn-github").onclick = async () => {
  if (!authToken) { $("auth-modal").classList.remove("hidden"); return; }
  const cfg = await (await fetch("/api/github/config")).json();
  $("btn-gh-oauth").classList.toggle("hidden", !cfg.oauth_enabled);
  $("gh-token").placeholder = cfg.local_gh_available
    ? "Token optional — leave blank to use your PC's gh login"
    : "GitHub Personal Access Token (repo scope)";
  $("github-modal").classList.remove("hidden");
};
$("btn-gh-oauth").onclick = () => {
  const repo = encodeURIComponent($("gh-repo").value.trim());
  if (!repo) { $("gh-error").textContent = "Enter owner/repo first."; return; }
  window.location.href = `/api/github/oauth/login?repo=${repo}&token=${encodeURIComponent(authToken)}`;
};
$("btn-gh-close").onclick = () => $("github-modal").classList.add("hidden");

$("btn-gh-save").onclick = async () => {
  const res = await fetch("/api/github/connect", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${authToken}` },
    body: JSON.stringify({ github_repo: $("gh-repo").value, github_token: $("gh-token").value }),
  });
  const d = await res.json();
  if (!res.ok) { $("gh-error").textContent = d.detail || "Failed"; return; }
  githubConnected = true;
  $("github-modal").classList.add("hidden");
  updateAuthUI();
};

$("btn-logout").onclick = async () => {
  if (authToken) await fetch("/api/auth/logout", { method: "POST", headers: { Authorization: `Bearer ${authToken}` } });
  authToken = ""; userEmail = ""; isPro = false; githubConnected = false;
  completedSet = new Set(); savedCode = {}; activityMap = {};
  localStorage.clear();
  updateAuthUI(0, 0);
  currentLesson = null;
  await fetchCurriculum();
};

async function submitAuth(endpoint) {
  const res = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: $("auth-email").value.trim(), password: $("auth-pass").value }),
  });
  const data = await res.json();
  if (!res.ok) { $("auth-error").textContent = data.detail || "Auth failed"; return; }
  authToken = data.token; userEmail = data.email; isPro = data.is_pro;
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
  if (!authToken) { $("upgrade-msg").textContent = "Please sign in first to activate Pro."; return; }
  const res = await fetch("/api/upgrade", { method: "POST", headers: { Authorization: `Bearer ${authToken}` } });
  if (res.ok) {
    isPro = true; localStorage.setItem("dsa_pro", "1");
    $("upgrade-modal").classList.add("hidden");
    updateAuthUI();
    await fetchCurriculum();
  }
};

(async () => {
  const params = new URLSearchParams(window.location.search);
  const authErr = params.get("auth_error");
  if (params.get("oauth_token")) {
    authToken = params.get("oauth_token");
    userEmail = params.get("oauth_email") || "";
    isPro = params.get("oauth_pro") === "1";
    localStorage.setItem("dsa_token", authToken);
    localStorage.setItem("dsa_email", userEmail);
    localStorage.setItem("dsa_pro", isPro ? "1" : "0");
    window.history.replaceState({}, "", "/");
  } else if (authErr) {
    window.history.replaceState({}, "", "/");
    $("auth-error").textContent = authErr;
    $("auth-modal").classList.remove("hidden");
  }
  initMonacoEditor();
  await syncFromServer();
  updateAuthUI();
  await fetchCurriculum();
  initPyodideRuntime();
  const bill = await (await fetch("/api/billing/config")).json();
  if (bill.stripe_checkout_url) {
    $("btn-stripe-pay").classList.remove("hidden");
    $("btn-stripe-pay").onclick = () => window.open(bill.stripe_checkout_url, "_blank");
  }
})();
