/* BunkProof client tools: Exam Rescue, Viva, Quiz Battle, Flowcharts, Code Builder, Attendance, Planner. */
(function () {
  "use strict";

  var BP = window.BP;
  if (!BP) return;
  var esc = BP.esc, api = BP.api, toast = BP.toast, go = BP.go, md = BP.md, setUsage = BP.setUsage,
    setBusy = BP.setBusy, showError = BP.showError, fmtDate = BP.fmtDate, fmtDayLabel = BP.fmtDayLabel,
    timeLeft = BP.timeLeft, emptyState = BP.emptyState, uploadPdf = BP.uploadPdf, copyText = BP.copyText,
    resultItemHtml = BP.resultItemHtml, registerView = BP.registerView, icon = BP.icon;
  function el(id) { return document.getElementById(id); }
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function dateInputValue(date) {
    return date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate());
  }
  function localDateTimeInput(value) {
    var d = new Date(value);
    if (isNaN(d.getTime())) return "";
    return dateInputValue(d) + "T" + pad(d.getHours()) + ":" + pad(d.getMinutes());
  }
  function currentChart() {
    var list = fl.charts || [];
    for (var i = 0; i < list.length; i++) if (list[i].id === fl.currentId) return list[i];
    return null;
  }
  function triggerDownload(blob, filename) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
  }

  // =====================================================================
  // 6. Exam Rescue
  // =====================================================================
  var ex = { plans: null, title: "", examDate: "", dailyHours: "3", syllabus: "", generating: false };

  function planHtml(plan) {
    var days = plan.plan || [];
    return '<article class="card plan-card"><div class="plan-head"><div><h3>' + esc(plan.title) + '</h3><p class="item-sub">Exam on ' + esc(fmtDate(plan.exam_date)) +
      " · " + days.length + " study day" + (days.length === 1 ? "" : "s") + " · about " + esc(plan.daily_hours) + ' hrs/day</p></div>' +
      '<button class="btn btn-sm btn-danger" type="button" data-del-plan="' + esc(plan.id) + '">Delete</button></div><div class="plan-days">' +
      days.map(function (day) {
        return '<div class="plan-day"><div class="day-num"><strong>' + esc(day.day) + '</strong><small>Day</small></div><div class="day-body">' +
          "<h4>" + esc(day.focus) + '</h4><p class="day-date">' + esc(fmtDayLabel(day.date)) + ", " + esc(fmtDate(day.date)) + " · " + esc(day.hours) + " hr" + (Number(day.hours) === 1 ? "" : "s") + "</p>" +
          '<div class="pill-list">' + (day.topics || []).map(function (t) { return '<span class="chip">' + esc(t) + "</span>"; }).join("") + "</div>" +
          '<ul class="task-list">' + (day.tasks || []).map(function (t) { return '<li><label><input type="checkbox"><span>' + esc(t) + "</span></label></li>"; }).join("") + "</ul>" +
          "</div></div>";
      }).join("") + "</div></article>";
  }

  function paintExam(main) {
    var today = dateInputValue(new Date());
    var maxD = new Date(); maxD.setDate(maxD.getDate() + 30);
    var maxDate = dateInputValue(maxD);
    if (!ex.examDate) { var def = new Date(); def.setDate(def.getDate() + 7); ex.examDate = dateInputValue(def); }
    var hoursOptions = "";
    for (var h = 1; h <= 10; h++) hoursOptions += '<option value="' + h + '"' + (String(h) === String(ex.dailyHours) ? " selected" : "") + ">" + h + " hour" + (h === 1 ? "" : "s") + " / day</option>";
    main.innerHTML =
      '<div class="page-head"><div><h2 class="page-title">Exam Rescue</h2><p class="page-sub">Tell BunkProof your exam date, daily study time and syllabus. Get a day-by-day plan that covers everything before the exam.</p></div></div>' +
      '<div class="split-wide">' +
        '<form class="card card-pad" id="exam-form" novalidate>' +
          '<h3 class="section-title">Plan an exam</h3>' +
          '<div class="field"><label for="exam-title">Exam name</label><input id="exam-title" type="text" maxlength="80" placeholder="e.g. Biology Final" value="' + esc(ex.title) + '"></div>' +
          '<div class="form-row"><div class="field"><label for="exam-date">Exam date</label><input id="exam-date" type="date" min="' + today + '" max="' + maxDate + '" value="' + esc(ex.examDate) + '"></div>' +
          '<div class="field"><label for="exam-hours">Study time</label><select id="exam-hours">' + hoursOptions + "</select></div></div>" +
          '<div class="field"><label for="exam-syllabus">Syllabus</label><textarea id="exam-syllabus" rows="8" maxlength="4000" placeholder="List your chapters or topics, one per line…">' + esc(ex.syllabus) + "</textarea></div>" +
          '<div id="exam-error" class="form-error" role="alert" hidden></div>' +
          '<button id="exam-generate" class="btn btn-primary btn-block" type="submit">' + icon("sparkles") + ' Build my daily plan</button>' +
          '<p class="hint" style="margin-top:8px">Plans exams in the next 30 days. Uses 1 AI request. You can tick off tasks as you study.</p>' +
        "</form>" +
        '<section class="stack" id="exam-plans">' +
          (ex.plans === null ? '<div class="loading-box"><span class="spinner"></span> Loading your plans…</div>' :
            !ex.plans.length ? emptyState("exam", "No exam plans yet", "Add your exam date and syllabus on the left. Your daily plan will appear here and stay saved for revision.", "") :
            ex.plans.map(planHtml).join("")) +
        "</section>" +
      "</div>";

    ["exam-title", "exam-date", "exam-hours", "exam-syllabus"].forEach(function (id) {
      var input = el(id);
      if (!input) return;
      input.addEventListener("input", function () {
        if (id === "exam-title") ex.title = input.value;
        if (id === "exam-date") ex.examDate = input.value;
        if (id === "exam-hours") ex.dailyHours = input.value;
        if (id === "exam-syllabus") ex.syllabus = input.value;
      });
      input.addEventListener("change", function () {
        if (id === "exam-hours") ex.dailyHours = input.value;
        if (id === "exam-date") ex.examDate = input.value;
      });
    });
    var form = el("exam-form");
    if (form) form.addEventListener("submit", function (event) {
      event.preventDefault();
      ex.title = el("exam-title").value.trim();
      ex.examDate = el("exam-date").value;
      ex.dailyHours = el("exam-hours").value;
      ex.syllabus = el("exam-syllabus").value;
      if (!ex.examDate) { showError("exam-error", "Choose your exam date."); return; }
      if (ex.syllabus.trim().length < 10) { showError("exam-error", "Add at least a few syllabus topics (10 characters or more)."); return; }
      showError("exam-error", "");
      var btn = el("exam-generate");
      setBusy(btn, true, "Building your plan…");
      api("/api/exam-plans/generate", { method: "POST", body: { title: ex.title, exam_date: ex.examDate, daily_hours: Number(ex.dailyHours), syllabus: ex.syllabus } }).then(function (data) {
        ex.plans = [data.plan].concat(ex.plans || []);
        ex.title = ""; ex.syllabus = "";
        if (data.ai) setUsage(data.ai);
        paintExam(main);
        toast("Your daily plan is ready.", "success");
      }).catch(function (err) {
        setBusy(btn, false);
        showError("exam-error", err.message);
        toast(err.message, "error");
      });
    });
    var plansEl = el("exam-plans");
    if (plansEl) plansEl.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-del-plan]");
      if (!btn) return;
      var id = btn.getAttribute("data-del-plan");
      if (!window.confirm("Delete this study plan?")) return;
      btn.disabled = true;
      api("/api/exam-plans/" + encodeURIComponent(id), { method: "DELETE" }).then(function () {
        ex.plans = (ex.plans || []).filter(function (p) { return p.id !== id; });
        paintExam(main);
        toast("Study plan deleted.", "success");
      }).catch(function (err) { toast(err.message, "error"); btn.disabled = false; });
    });
  }

  registerView("exam-rescue", {
    title: "Exam Rescue",
    render: function (main) {
      return api("/api/exam-plans").then(function (data) {
        ex.plans = data.plans || [];
        paintExam(main);
      });
    }
  });

  // =====================================================================
  // 7. Viva Simulator
  // =====================================================================
  var v = { session: null, subject: "", maxQuestions: "5", starting: false, answering: false, draft: "", finishing: false };

  function paintViva(main) {
    var s = v.session;
    if (!s) {
      main.innerHTML =
        '<div class="page-head"><div><h2 class="page-title">Viva Simulator</h2><p class="page-sub">Face a strict examiner. Answer out loud in your head, then type your answer. The examiner asks follow-up questions and gives you a score at the end.</p></div></div>' +
        '<div class="viva-shell"><form class="card card-pad" id="viva-form" novalidate>' +
          '<h3 class="section-title">' + icon("cap") + ' Start a viva</h3>' +
          '<p class="muted">Pick a subject you are revising. The examiner tests real understanding, not just definitions.</p>' +
          '<div class="field"><label for="viva-subject">Subject</label><input id="viva-subject" type="text" maxlength="100" placeholder="e.g. Data Structures, Organic Chemistry" value="' + esc(v.subject) + '"></div>' +
          '<div class="field"><label for="viva-count">Number of questions</label><select id="viva-count">' +
            [3, 5, 7].map(function (x) { return '<option value="' + x + '"' + (v.maxQuestions === String(x) ? " selected" : "") + ">" + x + " questions</option>"; }).join("") +
          "</select></div>" +
          '<div id="viva-error" class="form-error" role="alert" hidden></div>' +
          '<button id="viva-start" class="btn btn-primary btn-block" type="submit">Start viva</button>' +
          '<p class="hint" style="margin-top:8px">Uses 1 AI request to start. Each answer uses 1 more request. You can end early after one answer.</p>' +
        "</form></div>";
      var subjectEl = el("viva-subject"), countEl = el("viva-count");
      if (subjectEl) subjectEl.addEventListener("input", function () { v.subject = subjectEl.value; });
      if (countEl) countEl.addEventListener("change", function () { v.maxQuestions = countEl.value; });
      var form = el("viva-form");
      if (form) form.addEventListener("submit", function (event) {
        event.preventDefault();
        v.subject = subjectEl ? subjectEl.value.trim() : "";
        v.maxQuestions = countEl ? countEl.value : "5";
        if (v.subject.length < 2) { showError("viva-error", "Enter a subject with at least 2 characters."); return; }
        showError("viva-error", "");
        var btn = el("viva-start");
        setBusy(btn, true, "Inviting the examiner…");
        api("/api/viva", { method: "POST", body: { subject: v.subject, max_questions: Number(v.maxQuestions) } }).then(function (data) {
          v.session = data.viva; v.draft = ""; v.answering = false;
          if (data.ai) setUsage(data.ai);
          paintViva(main);
        }).catch(function (err) {
          setBusy(btn, false);
          showError("viva-error", err.message);
          toast(err.message, "error");
        });
      });
      return;
    }

    var completed = s.status === "completed";
    var messagesHtml = (s.messages || []).map(function (m) {
      if (m.role === "examiner") return '<div class="viva-msg examiner"><small>Examiner</small>' + md(m.content) + "</div>";
      return '<div class="viva-msg student"><small>You</small>' + md(m.content) +
        (m.feedback ? '<div class="viva-feedback"><strong>Examiner:</strong> ' + esc(m.feedback) + '<span class="score-chip">' + esc(m.score) + "/10</span></div>" : "") + "</div>";
    }).join("");
    if (v.answering) messagesHtml += '<div class="viva-msg examiner"><small>Examiner</small><div class="typing" aria-label="Examiner is thinking"><i></i><i></i><i></i></div></div>';

    main.innerHTML =
      '<div class="page-head"><div><h2 class="page-title">Viva Simulator</h2><p class="page-sub">Answer each question carefully. The examiner scores every answer and asks a follow-up.</p></div>' +
      '<button id="viva-new-top" class="btn btn-secondary" type="button">New viva</button></div>' +
      '<div class="viva-shell card" style="overflow:hidden">' +
        '<div class="viva-head"><div><strong>' + esc(s.subject) + '</strong><p class="item-sub mb-0">' + (completed ? "Viva finished" : "Question " + s.question_count + " of " + s.max_questions) + "</p></div>" +
          '<span class="badge ' + (completed ? "badge-green" : "badge-indigo") + '">' + (completed ? "Completed" : "In progress") + "</span></div>" +
        (completed ? '<div class="final-score"><div class="big">' + (s.percentage === null ? "—" : s.percentage + "%") + "</div><p><strong>" + esc(s.total_score) + " / " + (s.answered * 10) + " marks</strong><br>" + esc(s.final_verdict || "Viva complete.") + "</p></div>" : "") +
        '<div class="viva-messages" id="viva-messages">' + (messagesHtml || "") + "</div>" +
        (completed ?
          '<div class="viva-controls"><button id="viva-new" class="btn btn-primary btn-block" type="button">Start a new viva</button></div>' :
          '<div class="viva-controls"><textarea id="viva-answer" rows="3" maxlength="3000" placeholder="Type your answer here…" aria-label="Your answer">' + esc(v.draft) + "</textarea>" +
            '<div id="viva-error" class="form-error" role="alert" hidden style="margin:8px 0 0"></div>' +
            '<div class="form-actions" style="justify-content:space-between"><button id="viva-finish" class="btn btn-secondary" type="button">End viva early</button>' +
            '<button id="viva-send" class="btn btn-primary" type="button"' + (v.answering ? " disabled" : "") + ">" + (v.answering ? '<span class="spinner"></span> Examiner is thinking' : "Send answer") + "</button></div></div>") +
      "</div>";

    var box = el("viva-messages");
    if (box) box.scrollTop = box.scrollHeight;

    var newTop = el("viva-new-top"), newBottom = el("viva-new");
    [newTop, newBottom].forEach(function (btn) {
      if (btn) btn.addEventListener("click", function () {
        if (v.answering) return;
        var hadAnswers = !!(v.session && v.session.answered);
        if (hadAnswers && !window.confirm("Start a new viva? This viva will be cleared from this screen.")) return;
        v.session = null; v.draft = ""; v.answering = false;
        paintViva(main);
      });
    });

    var input = el("viva-answer");
    if (input) input.addEventListener("input", function () { v.draft = input.value; });

    var send = el("viva-send");
    if (send) send.addEventListener("click", function () {
      if (v.answering) return;
      v.draft = input ? input.value : "";
      var answer = v.draft.trim();
      if (!answer) { showError("viva-error", "Type your answer before you send it."); return; }
      showError("viva-error", "");
      v.answering = true;
      paintViva(main);
      api("/api/viva/" + encodeURIComponent(v.session.id) + "/answer", { method: "POST", body: { answer: answer } }).then(function (data) {
        v.session = data.viva; v.draft = ""; v.answering = false;
        if (data.ai) setUsage(data.ai);
        paintViva(main);
        if (v.session.status === "completed") toast("Viva finished. Your score is ready.", "success");
      }).catch(function (err) {
        v.answering = false;
        paintViva(main);
        showError("viva-error", err.message);
        toast(err.message, "error");
      });
    });

    var finish = el("viva-finish");
    if (finish) finish.addEventListener("click", function () {
      if (v.answering || v.finishing) return;
      if (!window.confirm("End the viva now and get your score?")) return;
      v.finishing = true;
      setBusy(finish, true, "Scoring…");
      api("/api/viva/" + encodeURIComponent(v.session.id) + "/finish", { method: "POST", body: {} }).then(function (data) {
        v.finishing = false;
        v.session = data.viva;
        paintViva(main);
      }).catch(function (err) {
        v.finishing = false;
        setBusy(finish, false);
        showError("viva-error", err.message);
        toast(err.message, "error");
      });
    });
  }

  registerView("viva", {
    title: "Viva Simulator",
    render: function (main) { paintViva(main); }
  });

  // =====================================================================
  // 8. Quiz Battle
  // =====================================================================
  var b = { battle: null, questions: null, result: null, index: 0, answers: [], topic: "", count: "5", createError: "", joinError: "",
    joinCode: "", creating: false, joining: false, submitting: false, loadingCode: false, poll: null };

  function stopPoll() { if (b.poll) { clearInterval(b.poll); b.poll = null; } }

  function leaderboardHtml(board) {
    if (!board || !board.length) return '<p class="hint">No players yet. Be the first to join.</p>';
    return board.map(function (p) {
      var medal = "#" + p.rank;
      return '<div class="lb-row' + (p.is_me ? " me" : "") + '"><div class="lb-rank">' + medal + "</div>" +
        '<div class="lb-name">' + esc(p.name) + (p.is_me ? " (you)" : "") + "<small>" + (p.completed ? p.correct + " of " + p.total + " correct" : "Playing…") + "</small></div>" +
        '<div class="lb-score">' + (p.completed ? p.score + " / " + p.total : "—") + "</div></div>";
    }).join("");
  }

  function updateLeaderboardDom() {
    if (!b.battle) return;
    var board = el("battle-leaderboard");
    if (board) board.innerHTML = leaderboardHtml(b.battle.leaderboard);
    var count = el("battle-participant-count");
    if (count) count.textContent = (b.battle.participants || 0) + " player" + (b.battle.participants === 1 ? "" : "s");
  }

  function startBattlePoll(code) {
    stopPoll();
    b.poll = setInterval(function () {
      if (document.hidden) return;
      api("/api/battles/" + encodeURIComponent(code) + "/leaderboard").then(function (data) {
        if (!b.battle || b.battle.code !== code) return;
        b.battle.leaderboard = data.leaderboard || [];
        b.battle.participants = data.participants || 0;
        updateLeaderboardDom();
      }).catch(function () { /* keep the last leaderboard; the next poll will retry */ });
    }, 3000);
  }

  function battleLink(code) { return window.location.origin + "/battle/" + code; }

  function paintBattle(main) {
    if (!b.battle) {
      main.innerHTML =
        '<div class="page-head"><div><h2 class="page-title">Quiz Battle</h2><p class="page-sub">Create a quiz on any topic, share one link, and race your friends on a live leaderboard. Everyone answers the same questions.</p></div></div>' +
        '<div class="battle-shell stack">' +
          '<form class="card card-pad" id="battle-form" novalidate>' +
            '<h3 class="section-title">' + icon("battle") + ' Create a battle</h3>' +
            '<p class="muted">You choose the topic and number of questions. BunkProof writes the quiz once. Your friends only need the link and a free account.</p>' +
            '<div class="form-row"><div class="field"><label for="battle-topic">Topic</label><input id="battle-topic" type="text" maxlength="100" placeholder="e.g. Indian Constitution, Calculus basics" value="' + esc(b.topic) + '"></div>' +
            '<div class="field"><label for="battle-count">Questions</label><select id="battle-count">' + ["5", "8", "10"].map(function (x) { return '<option value="' + x + '"' + (b.count === x ? " selected" : "") + ">" + x + " questions</option>"; }).join("") + "</select></div></div>" +
            '<div id="battle-create-error" class="form-error" role="alert"' + (b.createError ? "" : " hidden") + ">" + esc(b.createError) + "</div>" +
            '<button id="battle-create" class="btn btn-primary" type="submit">Create battle &amp; get link</button>' +
            '<p class="hint" style="margin-top:8px">Uses 1 AI request (only the host uses AI). Scores also update your Weak Topic Map.</p>' +
          "</form>" +
          '<form class="card card-pad" id="battle-open-form" novalidate>' +
            '<h3 class="section-title">Join with a code</h3>' +
            '<p class="muted">Got a 6-character code from a friend? Open the battle here.</p>' +
            '<div class="join-code-form"><div class="field"><label for="battle-code-input">Battle code</label><input id="battle-code-input" type="text" maxlength="6" placeholder="ABC123" autocomplete="off" style="text-transform:uppercase;letter-spacing:0.12em;font-weight:700" value="' + esc(b.joinCode) + '"></div>' +
            '<button class="btn btn-secondary" type="submit">Open battle</button></div>' +
            '<div id="battle-join-error" class="form-error" role="alert"' + (b.joinError ? "" : " hidden") + ' style="margin-top:10px">' + esc(b.joinError) + "</div>" +
          "</form>" +
        "</div>";
      var topicEl = el("battle-topic"), countEl = el("battle-count"), codeEl = el("battle-code-input");
      if (topicEl) topicEl.addEventListener("input", function () { b.topic = topicEl.value; });
      if (countEl) countEl.addEventListener("change", function () { b.count = countEl.value; });
      if (codeEl) codeEl.addEventListener("input", function () { b.joinCode = codeEl.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 6); codeEl.value = b.joinCode; });
      var createForm = el("battle-form");
      if (createForm) createForm.addEventListener("submit", function (event) {
        event.preventDefault();
        b.topic = topicEl ? topicEl.value.trim() : "";
        b.count = countEl ? countEl.value : "5";
        if (b.topic.length < 2) { b.createError = "Enter a topic with at least 2 characters."; paintBattle(main); return; }
        b.createError = "";
        var btn = el("battle-create");
        setBusy(btn, true, "Writing battle questions…");
        api("/api/battles", { method: "POST", body: { topic: b.topic, question_count: Number(b.count) } }).then(function (data) {
          b.battle = data.battle; b.questions = data.battle.questions || []; b.result = null; b.index = 0; b.answers = [];
          BP.state.battleCode = data.battle.code;
          window.history.replaceState(null, "", "/battle/" + data.battle.code);
          if (data.ai) setUsage(data.ai);
          paintBattle(main);
          startBattlePoll(data.battle.code);
          toast("Battle created. Share the link with your friends.", "success");
        }).catch(function (err) {
          b.createError = err.message;
          paintBattle(main);
          toast(err.message, "error");
        });
      });
      var openForm = el("battle-open-form");
      if (openForm) openForm.addEventListener("submit", function (event) {
        event.preventDefault();
        b.joinCode = codeEl ? codeEl.value.trim().toUpperCase() : "";
        if (b.joinCode.length !== 6) { b.joinError = "Enter the 6-character battle code."; paintBattle(main); return; }
        b.joinError = "";
        loadBattle(b.joinCode, main);
      });
      return;
    }

    var bt = b.battle;
    var code = bt.code;
    var link = battleLink(code);
    var content = "";
    if (!bt.joined) {
      content =
        '<div class="card lobby-card"><span class="badge badge-indigo">You are invited</span><h3>' + esc(bt.topic) + '</h3><p class="battle-topic">Hosted by ' + esc(bt.host_name) + " · " + bt.question_count + " questions</p>" +
          '<div id="battle-error" class="form-error" role="alert" hidden></div>' +
          '<button id="battle-join" class="btn btn-primary" type="button"' + (b.joining ? " disabled" : "") + ">" + (b.joining ? '<span class="spinner"></span> Joining…' : "Join battle") + "</button>" +
          '<p class="hint" style="margin-top:10px">You will answer the same questions as everyone else. Your score appears on the leaderboard when you submit.</p></div>';
    } else if (b.result) {
      content =
        '<div class="card card-pad"><div class="result-hero"><p class="result-score">' + b.result.correct + " / " + b.result.total + "</p><p>" + b.result.percent + '% · Your battle score</p></div>' +
          '<div class="row-wrap" style="justify-content:center;margin-bottom:16px"><button id="battle-back" class="btn btn-secondary" type="button">Back to battles</button><button id="battle-weak" class="btn btn-secondary" type="button">Weak Topic Map</button></div>' +
          '<div class="result-list">' + (b.result.results || []).map(resultItemHtml).join("") + "</div></div>";
    } else if (bt.completed) {
      var p = bt.participant || { score: 0, correct: 0, total: bt.question_count };
      content =
        '<div class="card card-pad"><div class="result-hero"><p class="result-score">' + p.correct + " / " + p.total + '</p><p>You finished this battle. Check the live leaderboard to see your rank.</p></div>' +
          '<div class="row-wrap" style="justify-content:center"><button id="battle-back" class="btn btn-secondary" type="button">Back to battles</button><button id="battle-weak" class="btn btn-secondary" type="button">Weak Topic Map</button></div></div>';
    } else {
      var questions = b.questions || bt.questions || [];
      if (!questions.length) {
        content = '<div class="card card-pad">' + emptyState("alert", "Questions are not available", "Reload this page. If the problem continues, ask the host for a new battle link.", "") + "</div>";
      } else {
        var qi = b.index, qn = questions.length, question = questions[qi], selected = b.answers[qi];
        content =
          '<div class="card card-pad">' +
            '<div class="quiz-progress"><span>Question ' + (qi + 1) + " of " + qn + "</span><span>Score counts on the leaderboard</span></div>" +
            '<div class="progress"><div class="progress-fill" style="width:' + Math.round(((qi + 1) / qn) * 100) + '%"></div></div>' +
            '<p class="question-text">' + esc(question.question) + "</p>" +
            '<div class="options" id="battle-options" role="radiogroup">' +
              question.options.map(function (opt, idx) {
                return '<label class="option' + (selected === idx ? " selected" : "") + '"><input type="radio" name="battle-option" value="' + idx + '"' + (selected === idx ? " checked" : "") + '><span class="option-letter">' + "ABCD"[idx] + '</span><span>' + esc(opt) + "</span></label>";
              }).join("") +
            "</div>" +
            '<div id="battle-error" class="form-error" role="alert" hidden style="margin-bottom:10px"></div>' +
            '<div class="quiz-nav"><button id="battle-prev" class="btn btn-secondary" type="button"' + (qi === 0 ? " disabled" : "") + ">Back</button>" +
              (qi === qn - 1 ? '<button id="battle-submit" class="btn btn-primary" type="button"' + (selected === undefined ? " disabled" : "") + ">Submit to leaderboard</button>" :
                '<button id="battle-next" class="btn btn-primary" type="button"' + (selected === undefined ? " disabled" : "") + ">Next</button>") +
            "</div>" +
          "</div>";
      }
    }

    main.innerHTML =
      '<div class="battle-shell">' +
        '<div class="share-box"><div class="share-top"><div><span class="badge badge-indigo">' + icon("battle") + ' Quiz Battle</span><h2 style="margin:7px 0 2px;font-size:1.35rem">' + esc(bt.topic) + '</h2><p class="hint mb-0">Host: ' + esc(bt.host_name) + " · " + bt.question_count + " questions</p></div>" +
          '<div class="code-badge" title="Battle code">' + esc(code) + "</div></div>" +
          '<label class="field-label" for="battle-link">Share this link with friends</label><div class="share-link-row"><input id="battle-link" type="text" readonly value="' + esc(link) + '" aria-label="Share link">' +
          '<button id="battle-copy" class="btn btn-primary" type="button">Copy link</button></div>' +
          '<p class="hint" style="margin-top:8px">Friends create a free account once, then open this link and join. No AI request is used when they join or answer.</p></div>' +
        '<div class="grid grid-2" style="align-items:start">' +
          "<div>" + content + "</div>" +
          '<aside class="card card-pad"><div class="between" style="margin-bottom:10px"><h3 class="section-title mb-0"><span class="live-dot"></span>Live leaderboard</h3><span class="badge badge-neutral" id="battle-participant-count">' + (bt.participants || 0) + " player" + (bt.participants === 1 ? "" : "s") + "</span></div>" +
            '<div class="leaderboard" id="battle-leaderboard">' + leaderboardHtml(bt.leaderboard) + "</div>" +
            '<p class="hint" style="margin-top:10px">Updates every 3 seconds. Ranks change as friends submit.</p></aside>' +
        "</div>" +
      "</div>";

    var copyBtn = el("battle-copy");
    if (copyBtn) copyBtn.addEventListener("click", function () { copyText(link); });
    var joinBtn = el("battle-join");
    if (joinBtn) joinBtn.addEventListener("click", function () {
      b.joining = true; paintBattle(main);
      api("/api/battles/" + encodeURIComponent(code) + "/join", { method: "POST", body: {} }).then(function (data) {
        b.joining = false; b.battle = data.battle; b.questions = data.battle.questions || []; b.index = 0; b.answers = []; b.result = null;
        paintBattle(main); startBattlePoll(code);
        toast("You joined the battle. Good luck!", "success");
      }).catch(function (err) {
        b.joining = false; paintBattle(main); showError("battle-error", err.message); toast(err.message, "error");
      });
    });
    var backBtn = el("battle-back");
    if (backBtn) backBtn.addEventListener("click", function () {
      stopPoll(); b.battle = null; b.questions = null; b.result = null; b.index = 0; b.answers = []; b.createError = ""; b.joinError = "";
      BP.state.battleCode = "";
      window.history.replaceState(null, "", "/#battle");
      paintBattle(main);
    });
    var weakBtn = el("battle-weak");
    if (weakBtn) weakBtn.addEventListener("click", function () { go("weak-topics"); });

    var optionsEl = el("battle-options");
    if (optionsEl) optionsEl.addEventListener("change", function (event) {
      if (event.target && event.target.name === "battle-option") {
        b.answers[b.index] = Number(event.target.value);
        Array.prototype.forEach.call(optionsEl.querySelectorAll(".option"), function (label, idx) { label.classList.toggle("selected", idx === b.answers[b.index]); });
        var nextBtn = el("battle-next") || el("battle-submit");
        if (nextBtn) nextBtn.disabled = false;
      }
    });
    var prevBtn = el("battle-prev");
    if (prevBtn) prevBtn.addEventListener("click", function () { if (b.index > 0) { b.index -= 1; paintBattle(main); window.scrollTo(0, 0); } });
    var nextBtn = el("battle-next");
    if (nextBtn) nextBtn.addEventListener("click", function () {
      if (b.answers[b.index] === undefined) { showError("battle-error", "Choose an answer first."); return; }
      b.index += 1; paintBattle(main); window.scrollTo(0, 0);
    });
    var submitBtn = el("battle-submit");
    if (submitBtn) submitBtn.addEventListener("click", function () {
      var qn = (b.questions || []).length;
      if (b.answers.length !== qn || b.answers.some(function (a) { return a === undefined; })) {
        showError("battle-error", "Answer every question before you submit."); return;
      }
      if (b.submitting) return;
      b.submitting = true;
      setBusy(submitBtn, true, "Submitting…");
      api("/api/battles/" + encodeURIComponent(code) + "/submit", { method: "POST", body: { answers: b.answers } }).then(function (data) {
        b.submitting = false; b.result = data.result; b.battle = data.battle;
        paintBattle(main);
        startBattlePoll(code);
        toast("Score submitted to the leaderboard!", "success");
      }).catch(function (err) {
        b.submitting = false; setBusy(submitBtn, false); showError("battle-error", err.message); toast(err.message, "error");
      });
    });
  }

  function loadBattle(code, main) {
    b.loadingCode = true; b.createError = ""; b.joinError = "";
    paintBattle(main);
    return api("/api/battles/" + encodeURIComponent(code)).then(function (data) {
      b.loadingCode = false;
      b.battle = data.battle; b.questions = data.battle.questions || []; b.result = null; b.index = 0; b.answers = [];
      BP.state.battleCode = data.battle.code;
      window.history.replaceState(null, "", "/battle/" + data.battle.code);
      paintBattle(main);
      startBattlePoll(data.battle.code);
    }).catch(function (err) {
      b.loadingCode = false; b.battle = null; BP.state.battleCode = "";
      b.joinError = err.message;
      paintBattle(main);
      toast(err.message, "error");
    });
  }

  registerView("battle", {
    title: "Quiz Battle",
    render: function (main) {
      if (b.loadingCode) { main.innerHTML = '<div class="loading-box"><span class="spinner"></span> Opening battle…</div>'; return; }
      if (BP.state.battleCode && (!b.battle || b.battle.code !== BP.state.battleCode)) {
        return loadBattle(BP.state.battleCode, main);
      }
      paintBattle(main);
      if (b.battle) startBattlePoll(b.battle.code);
    },
    leave: function () { stopPoll(); }
  });

  // =====================================================================
  // 9. Flowchart Maker
  // =====================================================================
  var fl = { charts: null, currentId: null, prompt: "", generating: false, svg: "", renderKey: 0 };

  function setFlowSvgButton() {
    var btn = el("flow-svg");
    if (btn) btn.disabled = !fl.svg;
  }

  function renderFlowSvg() {
    var chart = currentChart();
    var wrap = el("mermaid-wrap");
    if (!chart || !wrap) return;
    var key = ++fl.renderKey;
    fl.svg = "";
    setFlowSvgButton();
    wrap.innerHTML = '<div class="diagram-status"><span class="spinner"></span> Drawing diagram…</div>';
    import("https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs").then(function (mod) {
      var mermaid = mod.default;
      mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral", fontFamily: "inherit" });
      return mermaid.render("bp-mermaid-" + Date.now() + "-" + key, chart.mermaid);
    }).then(function (result) {
      if (key !== fl.renderKey) return;
      fl.svg = (result && result.svg) || "";
      wrap.innerHTML = fl.svg || '<div class="diagram-status">The diagram is empty.</div>';
      setFlowSvgButton();
    }).catch(function (err) {
      if (key !== fl.renderKey) return;
      console.warn("Mermaid preview failed", err);
      wrap.innerHTML = '<div class="diagram-status">Could not draw the preview here. The Mermaid code below is still ready to copy or download.</div>';
    });
  }

  function paintFlow(main) {
    var chart = currentChart();
    main.innerHTML =
      '<div class="page-head"><div><h2 class="page-title">Flowchart Maker</h2><p class="page-sub">Describe a process in plain words. BunkProof turns it into a Mermaid flowchart. Copy the code or download it as .mmd or .svg.</p></div></div>' +
      '<div class="split-wide">' +
        '<section class="stack">' +
          '<form class="card card-pad" id="flow-form" novalidate>' +
            '<h3 class="section-title">Describe a process</h3>' +
            '<div class="field"><label for="flow-prompt">What should the flowchart show?</label><textarea id="flow-prompt" rows="6" maxlength="2000" placeholder="e.g. How a student borrows a library book: check ID, search catalog, if available issue the book, else reserve it…">' + esc(fl.prompt) + "</textarea></div>" +
            '<div id="flow-error" class="form-error" role="alert" hidden></div>' +
            '<button id="flow-generate" class="btn btn-primary btn-block" type="submit">' + icon("sparkles") + ' Make flowchart</button>' +
            '<p class="hint" style="margin-top:8px">Uses 1 AI request. Steps and Yes/No branches work best.</p>' +
          "</form>" +
          '<div class="card card-pad"><h3 class="section-title">Your flowcharts (' + (fl.charts || []).length + ')</h3><div class="set-list" id="flow-list">' +
            ((fl.charts || []).length ? fl.charts.map(function (c) {
              return '<div class="row" style="align-items:stretch"><button type="button" class="item-row clickable grow' + (c.id === fl.currentId ? " active" : "") + '" data-chart="' + esc(c.id) + '"><span class="grow"><span class="item-title">' + esc(c.title) + '</span><span class="item-sub">' + esc(fmtDate(c.created_at, true)) + "</span></span></button>" +
                '<button type="button" class="icon-btn" data-del-chart="' + esc(c.id) + '" title="Delete flowchart" aria-label="Delete flowchart" style="color:#c53048">' + icon("trash") + '</button></div>';
            }).join("") : '<p class="hint">No flowcharts yet.</p>') +
          "</div></div>" +
        "</section>" +
        "<section>" +
          (!chart ? emptyState("flow", "No flowchart yet", "Describe a process on the left, like “How a bill becomes a law” or “Return process for an online order”.", "") :
            '<div class="card card-pad"><div class="project-head"><div><h3>' + esc(chart.title) + '</h3><p class="project-summary">' + esc(chart.prompt) + "</p></div>" +
              '<div class="row-wrap"><a class="btn btn-sm btn-primary" href="/api/flowcharts/' + encodeURIComponent(chart.id) + '/download" download>' + icon("download") + ' Download .mmd</a>' +
              '<button id="flow-svg" class="btn btn-sm btn-secondary" type="button" disabled>' + icon("download") + ' Download .svg</button></div></div>' +
              '<div class="mermaid-wrap" id="mermaid-wrap"><div class="diagram-status">Diagram preview</div></div>' +
              '<div class="code-block" style="margin-top:12px"><div class="code-head"><strong>Mermaid code</strong><div class="code-actions"><button class="code-btn" id="flow-copy" type="button">Copy code</button></div></div><pre class="code-pre">' + esc(chart.mermaid) + "</pre></div>" +
            "</div>") +
        "</section>" +
      "</div>";

    var promptEl = el("flow-prompt");
    if (promptEl) promptEl.addEventListener("input", function () { fl.prompt = promptEl.value; });
    var form = el("flow-form");
    if (form) form.addEventListener("submit", function (event) {
      event.preventDefault();
      fl.prompt = promptEl ? promptEl.value.trim() : "";
      if (fl.prompt.length < 5) { showError("flow-error", "Describe the process in a few words (at least 5 characters)."); return; }
      showError("flow-error", "");
      var btn = el("flow-generate");
      setBusy(btn, true, "Drawing the steps…");
      api("/api/flowcharts/generate", { method: "POST", body: { prompt: fl.prompt } }).then(function (data) {
        fl.charts = [data.flowchart].concat(fl.charts || []);
        fl.currentId = data.flowchart.id; fl.prompt = "";
        if (data.ai) setUsage(data.ai);
        paintFlow(main);
        renderFlowSvg();
        toast("Flowchart ready.", "success");
      }).catch(function (err) {
        setBusy(btn, false);
        showError("flow-error", err.message);
        toast(err.message, "error");
      });
    });
    var listEl = el("flow-list");
    if (listEl) listEl.addEventListener("click", function (event) {
      var delBtn = event.target.closest("[data-del-chart]");
      if (delBtn) {
        var id = delBtn.getAttribute("data-del-chart");
        if (!window.confirm("Delete this flowchart?")) return;
        api("/api/flowcharts/" + encodeURIComponent(id), { method: "DELETE" }).then(function () {
          fl.charts = (fl.charts || []).filter(function (c) { return c.id !== id; });
          if (fl.currentId === id) fl.currentId = fl.charts.length ? fl.charts[0].id : null;
          paintFlow(main);
          if (currentChart()) renderFlowSvg();
          toast("Flowchart deleted.", "success");
        }).catch(function (err) { toast(err.message, "error"); });
        return;
      }
      var btn = event.target.closest("[data-chart]");
      if (btn) {
        fl.currentId = btn.getAttribute("data-chart");
        paintFlow(main);
        renderFlowSvg();
      }
    });
    if (chart) {
      var copyBtn = el("flow-copy");
      if (copyBtn) copyBtn.addEventListener("click", function () { copyText(chart.mermaid); });
      var svgBtn = el("flow-svg");
      if (svgBtn) svgBtn.addEventListener("click", function () {
        if (!fl.svg) return;
        triggerDownload(new Blob([fl.svg], { type: "image/svg+xml;charset=utf-8" }), (chart.title || "flowchart").replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-|-$/g, "").toLowerCase() + ".svg");
      });
    }
  }

  registerView("flowcharts", {
    title: "Flowchart Maker",
    render: function (main) {
      return api("/api/flowcharts").then(function (data) {
        fl.charts = data.flowcharts || [];
        if (!fl.currentId || !fl.charts.some(function (c) { return c.id === fl.currentId; })) {
          fl.currentId = fl.charts.length ? fl.charts[0].id : null;
        }
        if (!fl.charts.length) fl.currentId = null;
        paintFlow(main);
        if (currentChart()) renderFlowSvg();
      });
    },
    leave: function () { fl.renderKey += 1; }
  });

  // =====================================================================
  // 10. Code Builder
  // =====================================================================
  var cb = { projects: null, currentId: null, description: "", activePath: null, generating: false };

  function currentProject() {
    var list = cb.projects || [];
    for (var i = 0; i < list.length; i++) if (list[i].id === cb.currentId) return list[i];
    return null;
  }

  function paintCodeBuilder(main) {
    var project = currentProject();
    var files = project ? (project.files || []) : [];
    var active = null;
    for (var i = 0; i < files.length; i++) if (files[i].path === cb.activePath) active = files[i];
    if (!active && files.length) { active = files[0]; cb.activePath = active.path; }

    main.innerHTML =
      '<div class="page-head"><div><h2 class="page-title">Code Builder</h2><p class="page-sub">Describe a small project. BunkProof writes the files and a README, then gives you everything as a zip. Read the code before you submit or deploy it.</p></div></div>' +
      '<div class="split-wide">' +
        '<section class="stack">' +
          '<form class="card card-pad" id="cb-form" novalidate>' +
            '<h3 class="section-title">Describe a project</h3>' +
            '<div class="field"><label for="cb-description">What should it do?</label><textarea id="cb-description" rows="7" maxlength="3000" placeholder="e.g. A Flask to-do list with SQLite, add and delete tasks, and a clean mobile page. Keep it small.">' + esc(cb.description) + "</textarea></div>" +
            '<div id="cb-error" class="form-error" role="alert" hidden></div>' +
            '<button id="cb-generate" class="btn btn-primary btn-block" type="submit">' + icon("sparkles") + ' Build my project</button>' +
            '<p class="hint" style="margin-top:8px">May take 20–60 seconds. Uses 1 AI request. Small projects work best (3–10 files).</p>' +
          "</form>" +
          '<div class="card card-pad"><h3 class="section-title">Your projects (' + (cb.projects || []).length + ')</h3><div class="set-list" id="cb-list">' +
            ((cb.projects || []).length ? cb.projects.map(function (p) {
              return '<div class="row" style="align-items:stretch"><button type="button" class="item-row clickable grow' + (p.id === cb.currentId ? " active" : "") + '" data-project="' + esc(p.id) + '"><span class="grow"><span class="item-title">' + esc(p.title) + '</span><span class="item-sub">' + (p.files || []).length + " files · " + esc(fmtDate(p.created_at, true)) + "</span></span></button>" +
                '<button type="button" class="icon-btn" data-del-project="' + esc(p.id) + '" title="Delete project" aria-label="Delete project" style="color:#c53048">' + icon("trash") + '</button></div>';
            }).join("") : '<p class="hint">No projects yet.</p>') +
          "</div></div>" +
        "</section>" +
        "<section>" +
          (!project ? emptyState("code", "No project yet", "Describe a small complete project on the left. Example: “A weather lookup page with HTML, CSS and JavaScript using a free weather API.”", "") :
            '<div class="card card-pad"><div class="project-head"><div><h3>' + esc(project.title) + '</h3><p class="project-summary">' + esc(project.description) + "</p></div>" +
              '<div class="row-wrap"><a class="btn btn-sm btn-primary" href="/api/code-projects/' + encodeURIComponent(project.id) + '/download" download>' + icon("download") + ' Download ZIP</a></div></div>' +
              '<p class="file-count">' + files.length + " files · includes README.md · zip downloads with folders</p>" +
              '<div class="file-layout"><div class="file-list" id="cb-files">' +
                files.map(function (file) { return '<button type="button" class="file-item' + (active && file.path === active.path ? " active" : "") + '" data-file="' + esc(file.path) + '">' + esc(file.path) + "</button>"; }).join("") +
              '</div><div class="code-block"><div class="code-head"><strong>' + esc(active ? active.path : "File") + '</strong><div class="code-actions"><button class="code-btn" id="cb-copy" type="button">Copy file</button></div></div>' +
                '<pre class="code-pre">' + esc(active ? active.content : "") + "</pre></div></div></div>") +
        "</section>" +
      "</div>";

    var descEl = el("cb-description");
    if (descEl) descEl.addEventListener("input", function () { cb.description = descEl.value; });
    var form = el("cb-form");
    if (form) form.addEventListener("submit", function (event) {
      event.preventDefault();
      cb.description = descEl ? descEl.value.trim() : "";
      if (cb.description.length < 10) { showError("cb-error", "Describe the project in a little more detail (at least 10 characters)."); return; }
      showError("cb-error", "");
      var btn = el("cb-generate");
      setBusy(btn, true, "Building your project…");
      api("/api/code-projects/generate", { method: "POST", body: { description: cb.description } }).then(function (data) {
        cb.projects = [data.project].concat(cb.projects || []);
        cb.currentId = data.project.id;
        cb.description = "";
        var list = data.project.files || [];
        var readme = list.filter(function (x) { return String(x.path).toLowerCase() === "readme.md"; })[0];
        cb.activePath = readme ? readme.path : (list[0] ? list[0].path : null);
        if (data.ai) setUsage(data.ai);
        paintCodeBuilder(main);
        toast("Project files are ready. Download the zip or read the files here.", "success");
      }).catch(function (err) {
        setBusy(btn, false);
        showError("cb-error", err.message);
        toast(err.message, "error");
      });
    });
    var listEl = el("cb-list");
    if (listEl) listEl.addEventListener("click", function (event) {
      var delBtn = event.target.closest("[data-del-project]");
      if (delBtn) {
        var id = delBtn.getAttribute("data-del-project");
        if (!window.confirm("Delete this project? The zip will no longer be available.")) return;
        api("/api/code-projects/" + encodeURIComponent(id), { method: "DELETE" }).then(function () {
          cb.projects = (cb.projects || []).filter(function (p) { return p.id !== id; });
          if (cb.currentId === id) {
            cb.currentId = cb.projects.length ? cb.projects[0].id : null;
            var next = currentProject();
            cb.activePath = next && next.files && next.files.length ? next.files[0].path : null;
          }
          paintCodeBuilder(main);
          toast("Project deleted.", "success");
        }).catch(function (err) { toast(err.message, "error"); });
        return;
      }
      var btn = event.target.closest("[data-project]");
      if (btn) {
        cb.currentId = btn.getAttribute("data-project");
        var p = currentProject();
        cb.activePath = p && p.files && p.files.length ? p.files[0].path : null;
        paintCodeBuilder(main);
      }
    });
    var filesEl = el("cb-files");
    if (filesEl) filesEl.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-file]");
      if (!btn) return;
      cb.activePath = btn.getAttribute("data-file");
      var y = window.scrollY;
      paintCodeBuilder(main);
      window.scrollTo(0, y);
    });
    var copyBtn = el("cb-copy");
    if (copyBtn) copyBtn.addEventListener("click", function () { if (active) copyText(active.content); });
  }

  registerView("code-builder", {
    title: "Code Builder",
    render: function (main) {
      return api("/api/code-projects").then(function (data) {
        cb.projects = data.projects || [];
        if (!cb.currentId || !cb.projects.some(function (p) { return p.id === cb.currentId; })) {
          cb.currentId = cb.projects.length ? cb.projects[0].id : null;
          cb.activePath = null;
        }
        paintCodeBuilder(main);
      });
    }
  });

  // =====================================================================
  // 11. Attendance "Can I bunk?" calculator
  // =====================================================================
  var at = { courses: null, editingId: null, name: "", attended: "", total: "", required: "75" };

  function paintAttendance(main) {
    var editing = !!at.editingId;
    var cards = (at.courses || []).map(function (c) {
      var s = c.stats || {};
      var status = s.status || "empty";
      var pctText = s.current_percent === null || s.current_percent === undefined ? "—" : s.current_percent + "%";
      var badgeCls = status === "safe" ? "badge-green" : status === "at_limit" ? "badge-yellow" : status === "below" ? "badge-red" : "badge-neutral";
      var badgeTxt = status === "safe" ? "Safe to bunk" : status === "at_limit" ? "At the limit" : status === "below" ? "Below required" : "No classes yet";
      return '<article class="card course-card ' + esc(status) + '"><div class="course-head"><div><h3>' + esc(c.name) + '</h3><p class="course-sub">' + c.attended + " of " + c.total + " classes attended</p></div>" +
        '<span class="badge ' + badgeCls + '">' + badgeTxt + "</span></div>" +
        '<div><div class="course-pct">' + pctText + '</div><p class="course-sub">Current attendance · ' + c.required_percent + "% required</p></div>" +
        '<div class="att-progress" title="Current attendance"><div class="att-progress-fill" style="width:' + Math.max(0, Math.min(100, Number(s.current_percent) || 0)) + '%"></div></div>' +
        '<div class="verdict ' + esc(status) + '">' + esc(s.message || "") + "</div>" +
        '<div class="course-actions"><button class="btn btn-sm btn-secondary" type="button" data-edit-course="' + esc(c.id) + '">Edit</button>' +
        '<button class="btn btn-sm btn-danger" type="button" data-del-course="' + esc(c.id) + '">Delete</button></div></article>';
    }).join("");

    main.innerHTML =
      '<div class="page-head"><div><h2 class="page-title">Can I Bunk?</h2><p class="page-sub">Add your courses and update the numbers after each class. BunkProof shows how many classes you can safely bunk, or how many you must attend to recover.</p></div></div>' +
      '<div class="split-wide">' +
        '<form class="card card-pad" id="att-form" novalidate>' +
          '<h3 class="section-title">' + (editing ? "Edit course" : "Add a course") + "</h3>" +
          '<p class="hint" style="margin-bottom:12px">Use the classes held so far. The calculator assumes you attend all classes after any bunks.</p>' +
          '<div class="field"><label for="att-name">Course name</label><input id="att-name" type="text" maxlength="80" placeholder="e.g. Physics" value="' + esc(at.name) + '"></div>' +
          '<div class="form-row"><div class="field"><label for="att-attended">Classes attended</label><input id="att-attended" type="number" min="0" max="10000" step="1" inputmode="numeric" placeholder="0" value="' + esc(at.attended) + '"></div>' +
          '<div class="field"><label for="att-total">Total classes held</label><input id="att-total" type="number" min="0" max="10000" step="1" inputmode="numeric" placeholder="0" value="' + esc(at.total) + '"></div></div>' +
          '<div class="field"><label for="att-required">Required attendance (%)</label><input id="att-required" type="number" min="1" max="100" step="1" inputmode="numeric" value="' + esc(at.required) + '"></div>' +
          '<div id="att-error" class="form-error" role="alert" hidden></div>' +
          '<div class="form-actions"><button id="att-save" class="btn btn-primary" type="submit">' + (editing ? "Update course" : "Add course") + "</button>" +
            (editing ? '<button id="att-cancel" class="btn btn-secondary" type="button">Cancel</button>' : "") + "</div>" +
        "</form>" +
        "<section>" +
          (!at.courses ? '<div class="loading-box"><span class="spinner"></span> Loading courses…</div>' :
            !at.courses.length ? emptyState("chart", "No courses yet", "Add a course on the left. Example: attended 16 of 20 classes, 75% required. BunkProof will tell you if you can bunk the next class.", "") :
            '<div class="course-grid">' + cards + "</div>") +
        "</section>" +
      "</div>";

    ["att-name", "att-attended", "att-total", "att-required"].forEach(function (id) {
      var input = el(id);
      if (!input) return;
      input.addEventListener("input", function () {
        if (id === "att-name") at.name = input.value;
        if (id === "att-attended") at.attended = input.value;
        if (id === "att-total") at.total = input.value;
        if (id === "att-required") at.required = input.value;
      });
    });
    var form = el("att-form");
    if (form) form.addEventListener("submit", function (event) {
      event.preventDefault();
      at.name = el("att-name").value.trim();
      at.attended = el("att-attended").value;
      at.total = el("att-total").value;
      at.required = el("att-required").value;
      if (!at.name) { showError("att-error", "Enter a course name."); return; }
      if (at.attended === "" || at.total === "") { showError("att-error", "Enter both classes attended and total classes held."); return; }
      var attended = Number(at.attended), total = Number(at.total), required = Number(at.required);
      if (!isFinite(attended) || !isFinite(total) || !isFinite(required) || Math.floor(attended) !== attended || Math.floor(total) !== total || Math.floor(required) !== required || attended < 0 || total < 0) {
        showError("att-error", "Use whole numbers of 0 or more for classes."); return;
      }
      if (attended > total) { showError("att-error", "Classes attended cannot be more than total classes held."); return; }
      if (required < 1 || required > 100) { showError("att-error", "Required attendance must be between 1 and 100."); return; }
      showError("att-error", "");
      var btn = el("att-save");
      setBusy(btn, true, "Saving…");
      var body = { name: at.name, attended: attended, total: total, required_percent: required };
      var editingId = at.editingId;
      var req = editingId ? api("/api/attendance/" + encodeURIComponent(editingId), { method: "PATCH", body: body }) : api("/api/attendance", { method: "POST", body: body });
      req.then(function () { return api("/api/attendance"); }).then(function (data) {
        at.courses = data.courses || [];
        at.editingId = null; at.name = ""; at.attended = ""; at.total = ""; at.required = "75";
        paintAttendance(main);
        toast(editingId ? "Course updated." : "Course added.", "success");
      }).catch(function (err) {
        setBusy(btn, false);
        showError("att-error", err.message);
        toast(err.message, "error");
      });
    });
    var cancelBtn = el("att-cancel");
    if (cancelBtn) cancelBtn.addEventListener("click", function () {
      at.editingId = null; at.name = ""; at.attended = ""; at.total = ""; at.required = "75";
      paintAttendance(main);
    });
    var section = main.querySelector("section");
    if (section) section.addEventListener("click", function (event) {
      var editBtn = event.target.closest("[data-edit-course]");
      var delBtn = event.target.closest("[data-del-course]");
      if (editBtn) {
        var c = (at.courses || []).filter(function (x) { return x.id === editBtn.getAttribute("data-edit-course"); })[0];
        if (!c) return;
        at.editingId = c.id; at.name = c.name; at.attended = String(c.attended); at.total = String(c.total); at.required = String(c.required_percent);
        paintAttendance(main);
        window.scrollTo(0, 0);
        var nameInput = el("att-name"); if (nameInput) nameInput.focus();
      } else if (delBtn) {
        var id = delBtn.getAttribute("data-del-course");
        if (!window.confirm("Delete this course from your attendance list?")) return;
        delBtn.disabled = true;
        api("/api/attendance/" + encodeURIComponent(id), { method: "DELETE" }).then(function () { return api("/api/attendance"); }).then(function (data) {
          at.courses = data.courses || [];
          if (at.editingId === id) { at.editingId = null; at.name = ""; at.attended = ""; at.total = ""; at.required = "75"; }
          paintAttendance(main);
          toast("Course deleted.", "success");
        }).catch(function (err) { toast(err.message, "error"); delBtn.disabled = false; });
      }
    });
  }

  registerView("attendance", {
    title: "Can I Bunk?",
    render: function (main) {
      if (at.courses === null) main.innerHTML = '<div class="loading-box"><span class="spinner"></span> Loading your courses…</div>';
      return api("/api/attendance").then(function (data) {
        at.courses = data.courses || [];
        if (at.editingId && !at.courses.some(function (c) { return c.id === at.editingId; })) {
          at.editingId = null; at.name = ""; at.attended = ""; at.total = ""; at.required = "75";
        }
        paintAttendance(main);
      });
    }
  });

  // =====================================================================
  // 12. Pomodoro timer + assignment deadline tracker
  // =====================================================================
  var pl = { assignments: null, title: "", subject: "", dueDate: "", priority: "medium", notes: "", editingId: "", saving: false };
  var pomo = {
    modes: [{ id: "focus", label: "Focus 25", minutes: 25 }, { id: "short", label: "Break 5", minutes: 5 }, { id: "long", label: "Long break 15", minutes: 15 }],
    mode: "focus", remaining: 25 * 60, running: false, endsAt: 0, interval: null, day: "", completed: 0
  };

  function todayKey() {
    var d = new Date();
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  }
  function loadPomoCount() {
    var key = todayKey();
    if (pomo.day !== key) {
      pomo.day = key;
      try { pomo.completed = parseInt(window.localStorage.getItem("bunkproof_pomo_" + key) || "0", 10) || 0; } catch (_) { pomo.completed = 0; }
    }
  }
  function savePomoCount() {
    try { window.localStorage.setItem("bunkproof_pomo_" + pomo.day, String(pomo.completed)); } catch (_) { /* private mode */ }
  }
  function pomoModeInfo(id) {
    for (var i = 0; i < pomo.modes.length; i++) if (pomo.modes[i].id === id) return pomo.modes[i];
    return pomo.modes[0];
  }
  function pomoDuration() { return pomoModeInfo(pomo.mode).minutes * 60; }
  function pomoTimeText() {
    var m = Math.floor(pomo.remaining / 60), s = pomo.remaining % 60;
    return pad(m) + ":" + pad(s);
  }
  function updatePomoDom() {
    var timeEl = el("pomo-time"), stateEl = el("pomo-state"), toggleEl = el("pomo-toggle"), countEl = el("pomo-count");
    if (!timeEl) return;
    timeEl.textContent = pomoTimeText();
    var total = pomoDuration();
    var label = pomo.mode === "focus" ? "Focus" : "Break";
    if (stateEl) stateEl.textContent = pomo.running ? label + " in progress…" : (pomo.remaining === total ? "Ready to " + (pomo.mode === "focus" ? "focus" : "take a break") : pomo.remaining === 0 ? "Time is up!" : "Paused");
    if (toggleEl) toggleEl.textContent = pomo.running ? "Pause" : (pomo.remaining < total && pomo.remaining > 0 ? "Resume" : "Start");
    if (countEl) countEl.textContent = pomo.completed + " focus session" + (pomo.completed === 1 ? "" : "s") + " completed today";
  }
  function stopPomoTimer() {
    if (pomo.interval) { clearInterval(pomo.interval); pomo.interval = null; }
    pomo.running = false;
  }
  function pomoTick() {
    if (!pomo.running) return;
    var ms = pomo.endsAt - Date.now();
    pomo.remaining = Math.max(0, Math.ceil(ms / 1000));
    if (pomo.remaining <= 0) {
      var finished = pomo.mode;
      stopPomoTimer();
      if (finished === "focus") {
        loadPomoCount();
        pomo.completed += 1;
        savePomoCount();
        pomo.mode = "short";
        pomo.remaining = pomoDuration();
        toast("Focus session complete! Take a 5-minute break.", "success");
      } else {
        pomo.mode = "focus";
        pomo.remaining = pomoDuration();
        toast("Break is over. Ready for another focus session?", "success");
      }
    }
    updatePomoDom();
  }
  function startPomoTimer() {
    var total = pomoDuration();
    if (pomo.remaining <= 0) pomo.remaining = total;
    pomo.endsAt = Date.now() + pomo.remaining * 1000;
    pomo.running = true;
    if (pomo.interval) clearInterval(pomo.interval);
    pomo.interval = setInterval(pomoTick, 300);
    updatePomoDom();
  }
  function pausePomoTimer() {
    pomo.remaining = Math.max(0, Math.ceil((pomo.endsAt - Date.now()) / 1000));
    stopPomoTimer();
    updatePomoDom();
  }

  function assignmentRowHtml(a) {
    var left = timeLeft(a.due_date);
    var rowCls = a.completed ? "done" : left.overdue ? "overdue" : left.cls === "due-soon" ? "soon" : "";
    return '<div class="assignment-row ' + rowCls + '"><input class="complete-check" type="checkbox" data-done="' + esc(a.id) + '"' + (a.completed ? " checked" : "") + ' aria-label="Mark done">' +
      '<div class="assignment-main"><p class="assignment-title">' + esc(a.title) + "</p>" +
      '<p class="assignment-meta">' + (a.subject ? '<span class="badge badge-neutral">' + esc(a.subject) + "</span>" : "") +
        '<span class="priority priority-' + esc(a.priority) + '"><i class="priority-dot"></i>' + esc(a.priority) + "</span>" +
        '<span class="' + (a.completed ? "" : left.cls) + '">' + (a.completed ? "Completed" : esc(left.text) + " · " + esc(fmtDate(a.due_date, true))) + "</span></p>" +
      (a.notes ? '<p class="assignment-notes">' + esc(a.notes) + "</p>" : "") +
      '<div class="row-wrap" style="margin-top:8px"><button class="btn btn-sm btn-secondary" type="button" data-edit-asg="' + esc(a.id) + '">Edit</button>' +
      '<button class="btn btn-sm btn-danger" type="button" data-del-asg="' + esc(a.id) + '">Delete</button></div></div></div>';
  }

  function paintPlanner(main) {
    loadPomoCount();
    var total = pomoDuration();
    var rows = (pl.assignments || []).slice().sort(function (a, c) {
      if (!!a.completed !== !!c.completed) return a.completed ? 1 : -1;
      return String(a.due_date).localeCompare(String(c.due_date));
    });
    var openCount = rows.filter(function (a) { return !a.completed; }).length;
    var editing = !!pl.editingId;
    main.innerHTML =
      '<div class="page-head"><div><h2 class="page-title">Pomodoro &amp; Deadlines</h2><p class="page-sub">Focus in 25-minute sprints, then track every assignment deadline in one place. The timer keeps running while you move around BunkProof.</p></div></div>' +
      '<div class="planner-grid">' +
        '<section class="card pomo-card">' +
          '<h3 class="section-title">' + icon("timer") + ' Pomodoro timer</h3>' +
          '<div class="pomo-modes" role="tablist">' + pomo.modes.map(function (m) { return '<button type="button" class="pomo-mode' + (pomo.mode === m.id ? " active" : "") + '" data-pomo-mode="' + m.id + '">' + esc(m.label) + "</button>"; }).join("") + "</div>" +
          '<div class="pomo-time" id="pomo-time" aria-live="off">' + pomoTimeText() + "</div>" +
          '<div class="pomo-state" id="pomo-state"></div>' +
          '<div class="pomo-controls"><button id="pomo-toggle" class="btn btn-primary" type="button">' + (pomo.running ? "Pause" : "Start") + '</button><button id="pomo-reset" class="btn btn-secondary" type="button">Reset</button></div>' +
          '<p class="pomo-count" id="pomo-count"></p>' +
        "</section>" +
        "<section>" +
          '<form class="card card-pad" id="asg-form" novalidate style="margin-bottom:16px">' +
            '<h3 class="section-title">' + (editing ? "Edit assignment" : "Add a deadline") + "</h3>" +
            '<div class="form-row"><div class="field"><label for="asg-title">Assignment title</label><input id="asg-title" type="text" maxlength="120" placeholder="e.g. Physics record submission" value="' + esc(pl.title) + '"></div>' +
            '<div class="field"><label for="asg-subject">Subject (optional)</label><input id="asg-subject" type="text" maxlength="80" placeholder="e.g. Physics" value="' + esc(pl.subject) + '"></div></div>' +
            '<div class="form-row"><div class="field"><label for="asg-due">Due date and time</label><input id="asg-due" type="datetime-local" value="' + esc(pl.dueDate) + '"></div>' +
            '<div class="field"><label for="asg-priority">Priority</label><select id="asg-priority">' + ["low", "medium", "high"].map(function (p) { return '<option value="' + p + '"' + (pl.priority === p ? " selected" : "") + ">" + p.charAt(0).toUpperCase() + p.slice(1) + "</option>"; }).join("") + "</select></div></div>" +
            '<div class="field"><label for="asg-notes">Notes (optional)</label><textarea id="asg-notes" rows="2" maxlength="1000" placeholder="e.g. Bring record book, get sign from lab teacher">' + esc(pl.notes) + "</textarea></div>" +
            '<div id="asg-error" class="form-error" role="alert" hidden></div>' +
            '<div class="form-actions"><button id="asg-save" class="btn btn-primary" type="submit">' + (editing ? "Save changes" : "Add deadline") + "</button>" +
              (editing ? '<button id="asg-cancel" class="btn btn-secondary" type="button">Cancel</button>' : "") + "</div>" +
          "</form>" +
          '<div class="between" style="margin-bottom:10px"><h3 class="section-title mb-0">Deadlines (' + openCount + " open)</h3><span class=\"hint\">" + (rows.length - openCount) + " completed</span></div>" +
          (pl.assignments === null ? '<div class="loading-box"><span class="spinner"></span> Loading deadlines…</div>' :
            !rows.length ? emptyState("timer", "No deadlines yet", "Add your next assignment or test on the left. Overdue work turns red and work due within a day turns amber.", "") :
            '<div class="stack-list" id="asg-list">' + rows.map(assignmentRowHtml).join("") + "</div>") +
        "</section>" +
      "</div>";

    updatePomoDom();

    BP.qsa("[data-pomo-mode]", main).forEach(function (btn) {
      btn.addEventListener("click", function () {
        var modeId = btn.getAttribute("data-pomo-mode");
        stopPomoTimer();
        pomo.mode = modeId;
        pomo.remaining = pomoDuration();
        paintPlanner(main);
      });
    });
    var toggle = el("pomo-toggle");
    if (toggle) toggle.addEventListener("click", function () { if (pomo.running) pausePomoTimer(); else startPomoTimer(); });
    var reset = el("pomo-reset");
    if (reset) reset.addEventListener("click", function () { stopPomoTimer(); pomo.remaining = pomoDuration(); updatePomoDom(); });

    ["asg-title", "asg-subject", "asg-due", "asg-priority", "asg-notes"].forEach(function (id) {
      var input = el(id);
      if (!input) return;
      var handler = function () {
        if (id === "asg-title") pl.title = input.value;
        if (id === "asg-subject") pl.subject = input.value;
        if (id === "asg-due") pl.dueDate = input.value;
        if (id === "asg-priority") pl.priority = input.value;
        if (id === "asg-notes") pl.notes = input.value;
      };
      input.addEventListener("input", handler);
      input.addEventListener("change", handler);
    });
    var form = el("asg-form");
    if (form) form.addEventListener("submit", function (event) {
      event.preventDefault();
      pl.title = el("asg-title").value.trim();
      pl.subject = el("asg-subject").value.trim();
      pl.dueDate = el("asg-due").value;
      pl.priority = el("asg-priority").value;
      pl.notes = el("asg-notes").value.trim();
      if (!pl.title) { showError("asg-error", "Enter an assignment title."); return; }
      if (!pl.dueDate) { showError("asg-error", "Choose the due date and time."); return; }
      var due = new Date(pl.dueDate);
      if (isNaN(due.getTime())) { showError("asg-error", "Enter a valid due date and time."); return; }
      showError("asg-error", "");
      var btn = el("asg-save");
      if (pl.saving) return;
      pl.saving = true;
      setBusy(btn, true, "Saving…");
      var body = { title: pl.title, subject: pl.subject, due_date: due.toISOString(), priority: pl.priority, notes: pl.notes };
      var editingId = pl.editingId;
      var req = editingId ? api("/api/assignments/" + encodeURIComponent(editingId), { method: "PATCH", body: body }) : api("/api/assignments", { method: "POST", body: body });
      req.then(function () { return api("/api/assignments"); }).then(function (data) {
        pl.saving = false;
        pl.assignments = data.assignments || [];
        pl.editingId = ""; pl.title = ""; pl.subject = ""; pl.dueDate = ""; pl.priority = "medium"; pl.notes = "";
        paintPlanner(main);
        toast(editingId ? "Deadline updated." : "Deadline added.", "success");
      }).catch(function (err) {
        pl.saving = false;
        setBusy(btn, false);
        showError("asg-error", err.message);
        toast(err.message, "error");
      });
    });
    var cancelBtn = el("asg-cancel");
    if (cancelBtn) cancelBtn.addEventListener("click", function () {
      pl.editingId = ""; pl.title = ""; pl.subject = ""; pl.dueDate = ""; pl.priority = "medium"; pl.notes = "";
      paintPlanner(main);
    });
    var listEl = el("asg-list");
    if (listEl) {
      listEl.addEventListener("change", function (event) {
        var box = event.target.closest("[data-done]");
        if (!box) return;
        var id = box.getAttribute("data-done");
        box.disabled = true;
        api("/api/assignments/" + encodeURIComponent(id), { method: "PATCH", body: { completed: box.checked } }).then(function () { return api("/api/assignments"); }).then(function (data) {
          pl.assignments = data.assignments || [];
          paintPlanner(main);
          toast(box.checked ? "Marked as done. Nice work!" : "Moved back to open.", "success");
        }).catch(function (err) { box.disabled = false; box.checked = !box.checked; toast(err.message, "error"); });
      });
      listEl.addEventListener("click", function (event) {
        var editBtn = event.target.closest("[data-edit-asg]");
        var delBtn = event.target.closest("[data-del-asg]");
        if (editBtn) {
          var a = (pl.assignments || []).filter(function (x) { return x.id === editBtn.getAttribute("data-edit-asg"); })[0];
          if (!a) return;
          pl.editingId = a.id; pl.title = a.title; pl.subject = a.subject || ""; pl.dueDate = localDateTimeInput(a.due_date); pl.priority = a.priority || "medium"; pl.notes = a.notes || "";
          paintPlanner(main);
          var titleInput = el("asg-title"); if (titleInput) titleInput.focus();
        } else if (delBtn) {
          var id = delBtn.getAttribute("data-del-asg");
          if (!window.confirm("Delete this deadline?")) return;
          delBtn.disabled = true;
          api("/api/assignments/" + encodeURIComponent(id), { method: "DELETE" }).then(function () { return api("/api/assignments"); }).then(function (data) {
            pl.assignments = data.assignments || [];
            if (pl.editingId === id) { pl.editingId = ""; pl.title = ""; pl.subject = ""; pl.dueDate = ""; pl.priority = "medium"; pl.notes = ""; }
            paintPlanner(main);
            toast("Deadline deleted.", "success");
          }).catch(function (err) { toast(err.message, "error"); delBtn.disabled = false; });
        }
      });
    }
  }

  registerView("planner", {
    title: "Pomodoro & Deadlines",
    render: function (main) {
      loadPomoCount();
      if (pl.assignments === null) main.innerHTML = '<div class="loading-box"><span class="spinner"></span> Loading your planner…</div>';
      return api("/api/assignments").then(function (data) {
        pl.assignments = data.assignments || [];
        paintPlanner(main);
      });
    }
  });
})();
