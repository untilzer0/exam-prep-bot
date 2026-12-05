/* Mini App SPA: подготовка к экзаменам (IELTS / ОГЭ / ЕГЭ / ПДД) */
const TG = window.Telegram?.WebApp;
if (TG) {
  TG.ready();
  TG.expand();
}

const $ = (sel) => document.querySelector(sel);
const content = $("#content");
const backBtn = $("#backBtn");
const headerTitle = $("#headerTitle");
const loader = $("#loader");
const bottomnav = $("#bottomnav");

const state = {
  init: null,
  navStack: [],
  test: null,          // текущий тест
  aiMessages: [],      // история чата ИИ
  selectedPlan: null,
  progressExam: null,      // выбранный экзамен на экране прогресса
  progressSubject: null,   // выбранный предмет на экране прогресса
};

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function headers() {
  return {
    "Content-Type": "application/json",
    "X-Telegram-Init-Data": (TG && TG.initData) || "",
  };
}

async function api(path, method = "GET", body = null) {
  const opts = { method, headers: headers() };
  if (body !== null) opts.body = JSON.stringify(body);
  const r = await fetch(path, opts);
  let data;
  try { data = await r.json(); } catch { data = { ok: false, error: "bad response" }; }
  if (!data.ok) {
    const err = new Error(data.error || "error");
    err.data = data;
    err.status = r.status;
    throw err;
  }
  return data;
}

function showToast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(t._t);
  t._t = setTimeout(() => t.classList.remove("show"), 2200);
}

function setHeader(title, backTarget) {
  headerTitle.textContent = title;
  if (backTarget) {
    backBtn.classList.remove("hidden");
    backBtn.onclick = () => go(backTarget);
  } else {
    backBtn.classList.add("hidden");
  }
}

function go(view) {
  if (state.navStack.length > 0 && state.navStack[state.navStack.length - 1] === view) return;
  const current = views[view];
  if (!current) return;
  if (view !== "home" && view !== "examSelect") state.navStack.push(currentView);
  currentView = view;
  current.render();
  highlightNav(view);
  setNavVisible(view !== "examSelect" && view !== "subjectSelect");
  window.scrollTo(0, 0);
}

let currentView = null;
const views = {};

function back() {
  if (state.navStack.length === 0) return;
  const prev = state.navStack.pop();
  currentView = prev;
  views[prev].render();
  window.scrollTo(0, 0);
}
backBtn.addEventListener("click", back);

// ---------- нижняя навигация ----------
const TAB_MAP = {
  home: "home",
  lessons: "lessons", lesson: "lessons",
  test: "test",
  ai: "ai",
  more: "more", progress: "more", subscribe: "more", settings: "more",
};

function highlightNav(view) {
  const tab = TAB_MAP[view] || "home";
  document.querySelectorAll(".nav-item").forEach((b) =>
    b.classList.toggle("active", b.dataset.view === tab));
}

function setNavVisible(show) {
  if (bottomnav) bottomnav.style.display = show ? "flex" : "none";
}

function navTo(view) {
  state.navStack = [];
  if (view === "test") { startTest(); return; }
  go(view);
}

document.querySelectorAll(".nav-item").forEach((b) => {
  b.addEventListener("click", () => navTo(b.dataset.view));
});

// ---------- Утилиты отображения ----------

function limitBlock(field, used, limit) {
  const names = { lessons: "уроков", tests: "тестов", ai_messages: "сообщений ИИ" };
  return `<div class="card">
    <h2>⚠️ Лимит исчерпан</h2>
    <p>Бесплатный тариф: ${used}/${limit} ${names[field] || field} за сегодня.</p>
    <button class="btn" onclick="views.subscribe.render()">💎 Оформить подписку</button>
  </div>`;
}

function statusPill(subscribed) {
  return subscribed
    ? '<span class="badge-pill green">💎 Подписка</span>'
    : '<span class="badge-pill gray">🎁 Бесплатно</span>';
}

function skeleton(rows = 3, variant = "card") {
  const cls = variant === "line" ? "skeleton line" : variant === "tall" ? "skeleton tall" : "skeleton";
  return Array.from({ length: rows }, () => `<div class="${cls}"></div>`).join("");
}

// ---------- ЭКРАН: загрузка ----------

views.boot = {
  render() {
    setHeader("Подготовка");
    content.innerHTML = '<div class="loader">Загрузка…</div>';
  },
};

// ---------- ЭКРАН: выбор экзамена ----------

views.examSelect = {
  render() {
    setHeader("Подготовка");
    const exams = state.init.exams;
    const tiles = Object.entries(exams).map(([id, e]) => `
      <button class="tile" onclick="pickExam('${id}')">
        <span class="emoji">${e.emoji}</span>
        <span><b>${e.name}</b></span>
        <span class="sub">${e.desc}</span>
      </button>`).join("");
    content.innerHTML = `
      <div class="card hero">
        <div class="hero-emoji">🎓</div>
        <h1 class="hero-title">Подготовка к экзаменам</h1>
        <p class="hero-sub">Уроки, умные тесты с ИИ и помощник-репетитор — всё в одном.</p>
        <div class="hero-features">
          <span class="hf">📚 Уроки</span>
          <span class="hf">🧠 Адаптивные тесты</span>
          <span class="hf">🤖 ИИ-помощник</span>
        </div>
      </div>
      <div class="section-title">Выбери экзамен</div>
      <div class="grid">${tiles}</div>`;
  },
};

async function pickExam(examId) {
  try {
    const d = await api("/api/select_exam", "POST", { exam_id: examId });
    state.init.exam_id = examId;
    state.init.subject_id = null;
    state.subjectList = d.subjects;
    state.pendingExam = examId;
    setNavVisible(false);
    views.subjectSelect.render();
  } catch (e) { showToast("Ошибка: " + e.message); }
}

// ---------- ЭКРАН: выбор предмета ----------

views.subjectSelect = {
  render() {
    const examId = state.pendingExam || state.init.exam_id;
    const exam = state.init.exams[examId];
    setHeader(`${exam.emoji} ${exam.name}`);
    const subjects = state.subjectList || state.init.exams[examId].subjects;
    const tiles = Object.entries(subjects).map(([id, name]) => `
      <button class="tile" onclick="pickSubject('${examId}','${id}')">
        <span>${name}</span>
      </button>`).join("");
    content.innerHTML = `<h2 style="margin-bottom:8px">Выбери предмет</h2>
      <p style="color:var(--muted);margin-bottom:16px">Что будешь изучать?</p>
      <div class="grid">${tiles}</div>
      <button class="btn ghost" onclick="go('examSelect')">⬅️ Сменить экзамен</button>`;
  },
};

async function pickSubject(examId, subjectId) {
  try {
    await api("/api/select_subject", "POST", { exam_id: examId, subject_id: subjectId });
    state.init.exam_id = examId;
    state.init.subject_id = subjectId;
    state.navStack = [];
    go("home");
  } catch (e) { showToast("Ошибка: " + e.message); }
}

// ---------- ЭКРАН: главное меню ----------

views.home = {
  render() {
    const i = state.init;
    const exam = i.exams[i.exam_id];
    const subj = exam ? exam.subjects[i.subject_id] : "";
    setHeader("Подготовка");

    if (!i.exam_id || !i.subject_id) {
      content.innerHTML = `
        <div class="card" style="text-align:center;padding:30px 16px">
          <div style="font-size:46px">🎓</div>
          <h2 style="margin:10px 0 6px">Выбери экзамен</h2>
          <p>Укажи, к чему готовишься — IELTS, ОГЭ, ЕГЭ или ПДД.</p>
        </div>
        <button class="btn" onclick="go('examSelect')">🎯 Выбрать экзамен</button>`;
      return;
    }

    const hour = new Date().getHours();
    const greet = hour < 5 ? "Доброй ночи" : hour < 12 ? "Доброе утро" : hour < 18 ? "Добрый день" : "Добрый вечер";
    const name = i.user && i.user.first_name ? esc(i.user.first_name) : "";
    content.innerHTML = `
      <div class="greet">${greet}${name ? ", " + name : ""}! 👋</div>
      <p class="sub-head">Продолжим подготовку?</p>
      <div class="card">
        <div class="row-between">
          <div>
            <div class="muted" style="font-size:12px">Экзамен</div>
            <div style="font-size:18px;font-weight:800">${exam.emoji} ${exam.name}</div>
          </div>
          ${statusPill(i.subscribed)}
        </div>
        <p style="margin-top:8px">Предмет: <b style="color:var(--text)">${subj}</b></p>
      </div>
      <div class="card">
        <div class="stat-strip">
          <div class="ss-item"><div class="ss-val">${i.level}</div><div class="ss-label">Уровень</div></div>
          <div class="ss-item"><div class="ss-val">${i.xp}</div><div class="ss-label">Опыт (XP)</div></div>
          <div class="ss-item"><div class="ss-val">🔥 ${i.streak}</div><div class="ss-label">Серия дней</div></div>
        </div>
      </div>
      <div class="section-title">Начать</div>
      <div class="grid">
        <button class="tile" onclick="go('lessons')"><span class="emoji">📚</span><b>Уроки</b><span class="sub">Теория по темам</span></button>
        <button class="tile" onclick="startTest()"><span class="emoji">📝</span><b>Тест</b><span class="sub">Адаптивная сложность</span></button>
        <button class="tile" onclick="go('ai')"><span class="emoji">🤖</span><b>ИИ-помощник</b><span class="sub">Объяснит любую тему</span></button>
        <button class="tile" onclick="go('progress')"><span class="emoji">📊</span><b>Прогресс</b><span class="sub">Твои результаты</span></button>
      </div>`;
  },
};

// ---------- ЭКРАН: уроки ----------

views.lessons = {
  async render() {
    setHeader("Уроки", "home");
    content.innerHTML = skeleton(1, "line") + skeleton(4);
    try {
      const d = await api("/api/lessons");
      const items = d.lessons.map((l, idx) => `
        <button class="list-item" onclick="openLesson('${l.id}')">
          <span>${l.done ? "✅" : "📖"} <b>${esc(l.title)}</b></span>
          <span class="badge">${"⭐".repeat(l.difficulty)}</span>
        </button>`).join("");
      content.innerHTML = `<h2 style="margin-bottom:8px">${esc(d.subject_name)}</h2>
        <p style="color:var(--muted);margin-bottom:12px">${d.lessons.length} уроков</p>
        ${items || '<p>Уроков пока нет.</p>'}
        <button class="btn" onclick="startTest()">📝 Пройти тест</button>`;
    } catch (e) {
      if (e.data && e.data.error === "limit") {
        content.innerHTML = limitBlock(e.data.field, e.data.used, e.data.limit);
      } else { content.innerHTML = `<p>Ошибка: ${esc(e.message)}</p>`; }
    }
  },
};

async function openLesson(id) {
  try {
    const d = await api("/api/lesson", "POST", { lesson_id: id });
    state.lesson = d.lesson;
    views.lesson.render();
  } catch (e) {
    if (e.data && e.data.error === "limit") {
      content.innerHTML = limitBlock(e.data.field, e.data.used, e.data.limit);
    } else { showToast("Ошибка: " + e.message); }
  }
}

views.lesson = {
  render() {
    const l = state.lesson;
    setHeader(l.title, "lessons");
    content.innerHTML = `
      <div class="lesson-content">
        <p class="q-meta">Тема: ${esc(l.topic_name)} · Сложность ${"⭐".repeat(l.difficulty)}</p>
        ${l.content}
      </div>
      <button class="btn" onclick="startTest()">📝 Закрепить тестом</button>
      <button class="btn ghost" onclick="go('lessons')">📖 К списку уроков</button>`;
  },
};

// ---------- ЭКРАН: тест ----------

async function startTest() {
  setHeader("Тест", "home");
  content.innerHTML = `<div class="card" style="text-align:center;padding:42px 16px">
    <div style="font-size:36px">🤖</div>
    <p style="margin-top:10px">Готовлю персональные вопросы под твой уровень…</p>
  </div>`;
  try {
    const d = await api("/api/test/start", "POST", {});
    state.test = { ...d, answered: false };
    highlightNav("test");
    views.test.render();
  } catch (e) {
    if (e.data && e.data.error === "limit") {
      content.innerHTML = limitBlock(e.data.field, e.data.used, e.data.limit);
      setHeader("Тест", "home");
    } else if (e.data && e.data.error === "no questions") {
      showToast("Вопросов пока мало, выбери другой предмет");
    } else { showToast("Ошибка: " + e.message); }
  }
}

views.test = {
  render() {
    const t = state.test;
    const q = t.question;
    setHeader(`Тест ${t.index + 1}/${t.total}`, "home");
    content.innerHTML = `
      <p class="q-meta">${t.ai_generated ? "🤖 Вопросы подобраны ИИ · " : ""}Сложность ${"⭐".repeat(q.difficulty)}</p>
      <div class="q-text">${esc(q.text)}</div>
      <div id="options">${q.options.map((o, i) => `
        <button class="option" data-i="${i}" onclick="answer(${i})">${esc(o)}</button>`).join("")}
      </div>`;
  },
};

async function answer(choice) {
  const t = state.test;
  if (t.answered) return;
  t.answered = true;
  // блокируем кнопки
  document.querySelectorAll(".option").forEach((b) => (b.disabled = true));
  try {
    const d = await api("/api/test/answer", "POST", { choice });
    // подсветка
    const opts = document.querySelectorAll(".option");
    opts[d.correct_index].classList.add("correct");
    if (!d.is_correct) opts[choice].classList.add("wrong");
    if (TG) TG.HapticFeedback.notificationOccurred(d.is_correct ? "success" : "error");

    const expl = d.explanation ? `<p style="margin:12px 0"><b>💡</b> ${esc(d.explanation)}</p>` : "";
    const verdict = d.is_correct ? "✅ Верно!" : "❌ Неверно";
    let footer;
    if (d.done) {
      footer = `<button class="btn" onclick="showResult()">📊 Результат</button>`;
    } else {
      footer = `<button class="btn" onclick="nextQuestion()">➡️ Дальше</button>`;
    }
    content.insertAdjacentHTML("beforeend",
      `<div style="margin-top:14px"><b>${verdict}</b>${expl}${footer}</div>`);
    state.pendingResult = d;
    if (d.next) state.nextQuestion = d.next;
  } catch (e) { showToast("Ошибка: " + e.message); }
}

function nextQuestion() {
  const t = state.test;
  t.question = state.nextQuestion;
  t.index += 1;
  t.answered = false;
  views.test.render();
}

async function showResult() {
  const r = state.pendingResult;
  if (!r || !r.score) { showToast("Нет результата"); return; }
  const s = r.score;
  const verdict = s.pct >= 85 ? "🏆 Отлично!" : s.pct >= 60 ? "👍 Хорошо" : "💪 Потренируйся ещё";
  let diffNote = "";
  if (s.new_difficulty > s.old_difficulty) diffNote = `📈 Сложность повышена: ${"⭐".repeat(s.old_difficulty)} → ${"⭐".repeat(s.new_difficulty)}`;
  else if (s.new_difficulty < s.old_difficulty) diffNote = `📉 Сложность снижена: ${"⭐".repeat(s.old_difficulty)} → ${"⭐".repeat(s.new_difficulty)}`;
  setHeader("Результат", "home");
  content.innerHTML = `
    <div class="card" style="text-align:center">
      <div style="font-size:42px">${verdict}</div>
      <div style="font-size:30px;font-weight:800;margin:8px 0">${s.correct}/${s.total}</div>
      <p>Верно ${s.pct}%</p>
      ${diffNote ? `<p style="margin-top:8px">${diffNote}</p>` : ""}
      <div class="stat-strip" style="margin-top:16px">
        <div class="ss-item"><div class="ss-val">+${s.xp_gained}</div><div class="ss-label">Опыт</div></div>
        <div class="ss-item"><div class="ss-val">${s.level}</div><div class="ss-label">Уровень</div></div>
        <div class="ss-item"><div class="ss-val">🔥 ${s.streak}</div><div class="ss-label">Серия</div></div>
      </div>
    </div>
    <button class="btn" onclick="startTest()">📝 Ещё тест</button>
    <button class="btn ghost" onclick="askAIAboutMistakes()">🤖 Разобрать ошибки с ИИ</button>
    <button class="btn ghost" onclick="go('home')">🏠 В меню</button>`;
  state.test = null;
}

function askAIAboutMistakes() {
  highlightNav("ai");
  sendAI("Я только что прошёл тест. Разбери, где я мог ошибиться, и дай советы, что подтянуть.");
}

// ---------- ЭКРАН: ИИ-помощник ----------

const AI_QUICK = [
  "📖 Объясни простыми словами тему текущего предмета",
  "📅 Составь план подготовки на неделю",
  "🧠 Как лучше запоминать формулы и правила?",
  "💪 Подбодри меня и мотивируй",
];

function aiQuick(i) {
  sendAI(AI_QUICK[i]);
}

views.ai = {
  render() {
    setHeader("ИИ-помощник", "home");
    const msgs = state.aiMessages.length
      ? state.aiMessages.map((m) => `<div class="msg ${m.role}">${esc(m.text)}</div>`).join("")
      : '<div class="msg bot">Привет! Я ИИ-помощник. Спроси меня о любой теме — объясню понятно. 🤖</div>';
    const quickChips = state.aiMessages.length === 0
      ? `<div class="chip-scroll">${AI_QUICK.map((q, i) => `<button class="chip" onclick="aiQuick(${i})">${esc(q)}</button>`).join("")}</div>`
      : "";
    content.innerHTML = `
      <div class="chat" id="chat">${msgs}</div>
      ${quickChips}
      <div class="chat-input">
        <input id="aiInput" placeholder="Задай вопрос…" />
        <button class="btn" onclick="sendAI()">➤</button>
      </div>`;
    const inp = $("#aiInput");
    inp.focus();
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") sendAI(); });
  },
};

async function sendAI(textOverride) {
  const inp = $("#aiInput");
  const text = (textOverride != null ? textOverride : (inp ? inp.value : "")).trim();
  if (!text) return;
  if (inp) inp.value = "";
  state.aiMessages.push({ role: "user", text });
  views.ai.render();
  $("#chat").scrollIntoView({ behavior: "smooth", block: "end" });
  const chatEl = $("#chat");
  chatEl.insertAdjacentHTML("beforeend", '<div class="msg bot">🤖 Думаю…</div>');
  try {
    const d = await api("/api/ai", "POST", { message: text });
    state.aiMessages.push({ role: "bot", text: d.reply });
  } catch (e) {
    if (e.data && e.data.error === "limit") {
      state.aiMessages.push({ role: "bot", text: `⚠️ Лимит сообщений исчерпан (${e.data.used}/${e.data.limit}). Оформи подписку — будет безлимит.` });
    } else {
      state.aiMessages.push({ role: "bot", text: "⚠️ Не удалось получить ответ. Попробуй позже." });
    }
  }
  views.ai.render();
  $("#chat").scrollIntoView({ behavior: "smooth", block: "end" });
}

// ---------- ЭКРАН: прогресс ----------

views.progress = {
  render() {
    const i = state.init;
    const curExam = state.progressExam || i.exam_id;
    const curSubject = state.progressSubject || i.subject_id;
    setHeader("Прогресс", "home");

    const examChips = Object.entries(i.exams).map(([id, e]) =>
      `<button class="chip ${id === curExam ? "active" : ""}" onclick="selectProgressExam('${id}')">${e.emoji} ${e.name}</button>`).join("");

    const subjects = i.exams[curExam]?.subjects || {};
    const subjChips = Object.entries(subjects).map(([id, name]) =>
      `<button class="chip ${id === curSubject ? "active" : ""}" onclick="selectProgressSubject('${id}')">${name}</button>`).join("");

    content.innerHTML = `
      <div class="chip-scroll">${examChips}</div>
      <div class="chip-scroll">${subjChips}</div>
      <div id="progressBody">${skeleton(1, "line") + skeleton(2, "tall")}</div>`;

    views.progress.loadStats(curExam, curSubject);
  },

  async loadStats(examId, subjectId) {
    const body = document.getElementById("progressBody");
    if (!body) return;
    try {
      const d = await api(`/api/progress?exam_id=${examId}&subject_id=${subjectId}`);
      const dl = d.difficulty;
      const dlabels = { 1: "Начинающий", 2: "Базовый", 3: "Средний", 4: "Уверенный", 5: "Продвинутый" };
      body.innerHTML = `
        <div class="card">
          <h2>${esc(d.exam_name)} · ${esc(d.subject_name)}</h2>
          <p>${statusPill(d.subscribed)}</p>
        </div>
        <div class="card">
          <div class="section-title" style="margin-top:0">Уровень знаний</div>
          <div style="font-size:22px;font-weight:800">${"⭐".repeat(dl)}</div>
          <p class="muted">${dlabels[dl] || "—"} · уровень ${dl}/5</p>
        </div>
        <div class="card">
          <div class="section-title" style="margin-top:0">Точность ответов</div>
          <div style="font-size:22px;font-weight:800">${d.accuracy}%</div>
          <div class="bar"><div class="bar-fill" style="width:${d.accuracy}%"></div></div>
        </div>
        <div class="card">
          <div class="stat-row"><span>✅ Уроков пройдено</span><span class="v">${d.lessons_done}</span></div>
          <div class="stat-row"><span>📝 Тестов решено</span><span class="v">${d.tests_taken}</span></div>
          <div class="stat-row"><span>🎯 Верных ответов</span><span class="v">${d.correct}/${d.total_answered}</span></div>
        </div>`;
    } catch (e) {
      body.innerHTML = `<p class="muted">Ошибка: ${esc(e.message)}</p>`;
    }
  },
};

function selectProgressExam(examId) {
  state.progressExam = examId;
  const subjects = state.init.exams[examId].subjects;
  state.progressSubject = Object.keys(subjects)[0];
  views.progress.render();
}

function selectProgressSubject(subjectId) {
  state.progressSubject = subjectId;
  views.progress.render();
}

// ---------- ЭКРАН: подписка ----------

views.subscribe = {
  render() {
    setHeader("Подписка", "home");
    const i = state.init;
    const plans = i.plans.map((p) => `
      <div class="plan" onclick="selectPlan('${p.id}')" id="plan-${p.id}">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <b>${p.title}</b>
          <span class="price">${p.stars} ⭐</span>
        </div>
        <div class="per">${p.per_month_note}</div>
        ${p.badge ? `<span class="badge-tag">${p.badge}</span>` : ""}
      </div>`).join("");
    content.innerHTML = `
      <div class="card">
        <h2>${statusPill(i.subscribed)}</h2>
        <p>Подписка открывает <b>безлимит</b>: уроки, тесты и ИИ-помощник.</p>
      </div>
      <div class="section-title">Тарифы (чем дольше — тем выгоднее)</div>
      ${plans}
      <button class="btn" id="buyBtn" disabled onclick="buyPlan()">💳 Оплатить звёздами</button>`;
    state.selectedPlan = null;
  },
};

function selectPlan(id) {
  state.selectedPlan = id;
  document.querySelectorAll(".plan").forEach((p) => p.classList.remove("active"));
  const el = document.getElementById("plan-" + id);
  if (el) el.classList.add("active");
  $("#buyBtn").disabled = false;
}

async function buyPlan() {
  if (!state.selectedPlan) return;
  try {
    const d = await api("/api/invoice", "POST", { plan_id: state.selectedPlan });
    if (TG && TG.openInvoice) {
      TG.openInvoice(d.invoice_link, (status) => {
        if (status === "paid") { showToast("🎉 Подписка активирована!"); refreshInit(); }
      });
    } else {
      showToast("Открой ссылку на оплату: " + d.invoice_link);
    }
  } catch (e) { showToast("Ошибка: " + e.message); }
}

// ---------- ЭКРАН: настройки ----------

views.settings = {
  render() {
    const i = state.init;
    const exam = i.exams[i.exam_id];
    setHeader("Настройки", "home");
    content.innerHTML = `
      <div class="card">
        <h2>Текущий выбор</h2>
        <p>Экзамен: <b>${exam ? exam.emoji + " " + exam.name : "—"}</b></p>
        <p>Предмет: <b>${exam ? exam.subjects[i.subject_id] : "—"}</b></p>
      </div>
      <button class="btn" onclick="go('examSelect')">🔄 Сменить экзамен</button>
      <button class="btn ghost" onclick="changeSubject()">📌 Сменить предмет</button>`;
  },
};

function changeSubject() {
  const examId = state.init.exam_id;
  state.pendingExam = examId;
  state.subjectList = state.init.exams[examId].subjects;
  setNavVisible(false);
  views.subjectSelect.render();
}

// ---------- ЭКРАН: ещё ----------

views.more = {
  render() {
    const i = state.init;
    setHeader("Ещё");
    content.innerHTML = `
      <div class="card">
        <div class="row-between">
          <div>
            <div class="muted" style="font-size:12px">Статус</div>
            <div style="font-size:16px;font-weight:700">${i.subscribed ? "💎 Подписка активна" : "🎁 Бесплатный тариф"}</div>
          </div>
          ${statusPill(i.subscribed)}
        </div>
      </div>
      <div class="section-title">Разделы</div>
      <div class="menu-list">
        <button class="menu-item" onclick="go('progress')"><span class="mi-ico">📊</span><span>Прогресс</span><span class="chev">›</span></button>
        <button class="menu-item" onclick="go('subscribe')"><span class="mi-ico">💎</span><span>Подписка</span><span class="chev">›</span></button>
        <button class="menu-item" onclick="go('settings')"><span class="mi-ico">⚙️</span><span>Сменить экзамен / предмет</span><span class="chev">›</span></button>
      </div>
      <div class="section-title">О боте</div>
      <div class="card">
        <p>Подготовка к IELTS, ОГЭ, ЕГЭ и ПДД: уроки, тесты с адаптивной сложностью и ИИ-помощник на DeepSeek.</p>
      </div>`;
  },
};

// ---------- запуск ----------

async function refreshInit() {
  try {
    state.init = await api("/api/init", "POST", {});
  } catch (e) {
    content.innerHTML = `<p>Не удалось авторизоваться. Открой приложение из Telegram (кнопка «Открыть приложение»).</p><p style="color:var(--muted)">${esc(e.message)}</p>`;
    return false;
  }
  return true;
}

async function boot() {
  const ok = await refreshInit();
  if (!ok) return;
  const i = state.init;
  if (!i.exam_id) go("examSelect");
  else if (!i.subject_id) { state.pendingExam = i.exam_id; state.subjectList = i.exams[i.exam_id].subjects; go("subjectSelect"); }
  else go("home");
}

// глобальные функции для inline onclick
window.pickExam = pickExam;
window.pickSubject = pickSubject;
window.openLesson = openLesson;
window.startTest = startTest;
window.answer = answer;
window.nextQuestion = nextQuestion;
window.showResult = showResult;
window.sendAI = sendAI;
window.selectPlan = selectPlan;
window.buyPlan = buyPlan;
window.changeSubject = changeSubject;
window.go = go;
window.navTo = navTo;
window.selectProgressExam = selectProgressExam;
window.selectProgressSubject = selectProgressSubject;
window.aiQuick = aiQuick;
window.askAIAboutMistakes = askAIAboutMistakes;
window.views = views;

boot();
