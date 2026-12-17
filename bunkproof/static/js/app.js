/* BunkProof client: core helpers, navigation, and study views. Loaded before tools.js. */
(function () {
  "use strict";

  var cfg = window.BUNKPROOF || {};
  var BP = (window.BP = window.BP || {});
  var state = (BP.state = {
    csrf: cfg.csrf_token || "",
    user: cfg.user || null,
    ai: null,
    view: null,
    battleCode: cfg.initial_battle_code || ""
  });
  var views = (BP.views = BP.views || {});
  var toastTimer = null;

  // ----------------------------- Helpers -----------------------------
  function esc(value) {
    return String(value === null || value === undefined ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function val(id) {
    var el = document.getElementById(id);
    return el ? el.value : "";
  }

  function qs(sel, root) {
    return (root || document).querySelector(sel);
  }

  function qsa(sel, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(sel));
  }

  function makeErr(message, code, status) {
    var err = new Error(message);
    err.code = code || "error";
    err.status = status || 0;
    return err;
  }

  function parseDateValue(value) {
    if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
      var parts = value.split("-").map(Number);
      return new Date(parts[0], parts[1] - 1, parts[2]);
    }
    return new Date(value);
  }

  function fmtDate(value, withTime) {
    var d = parseDateValue(value);
    if (!d || isNaN(d.getTime())) return "";
    var opts = { day: "numeric", month: "short", year: "numeric" };
    if (withTime) {
      opts.hour = "2-digit";
      opts.minute = "2-digit";
    }
    return d.toLocaleString(undefined, opts);
  }

  function fmtDayLabel(value) {
    var d = parseDateValue(value);
    if (!d || isNaN(d.getTime())) return "";
    return d.toLocaleDateString(undefined, { weekday: "short" });
  }

  function timeLeft(value) {
    var d = new Date(value);
    if (isNaN(d.getTime())) return { text: "", cls: "", overdue: false };
    var diff = d.getTime() - Date.now();
    var overdue = diff < 0;
    var abs = Math.abs(diff);
    var mins = Math.round(abs / 60000);
    var hours = Math.round(abs / 3600000);
    var days = Math.round(abs / 86400000);
    var text;
    if (mins < 60) text = mins <= 1 ? "1 minute" : mins + " minutes";
    else if (hours < 24) text = hours === 1 ? "1 hour" : hours + " hours";
    else text = days === 1 ? "1 day" : days + " days";
    if (overdue) return { text: "Overdue by " + text, cls: "due-overdue", overdue: true };
    if (diff < 24 * 3600000) return { text: "Due in " + text, cls: "due-soon", overdue: false };
    return { text: "Due in " + text, cls: "", overdue: false };
  }

  function toast(message, type) {
    var el = document.getElementById("toast");
    if (!el) return;
    el.textContent = message;
    el.className = "toast show" + (type ? " " + type : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      el.className = "toast" + (type ? " " + type : "");
    }, type === "error" ? 6000 : 4200);
  }

  function showError(id, message) {
    var el = document.getElementById(id);
    if (!el) return;
    el.textContent = message || "";
    el.hidden = !message;
  }

  function setBusy(btn, on, label) {
    if (!btn) return;
    if (on) {
      if (!btn.dataset.original) btn.dataset.original = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner"></span> ' + esc(label || "Working…");
    } else {
      btn.disabled = false;
      if (btn.dataset.original) btn.innerHTML = btn.dataset.original;
    }
  }

  function emptyState(icon, title, text, buttonHtml) {
    return '<div class="empty"><span class="empty-icon" aria-hidden="true">' + icon + "</span><h3>" + esc(title) +
      "</h3><p>" + esc(text) + "</p>" + (buttonHtml || "") + "</div>";
  }

  function updateUsage() {
    var ai = state.ai;
    var text = document.getElementById("usage-text");
    var fill = document.getElementById("usage-fill");
    var pill = document.getElementById("usage-pill-text");
    if (!ai || typeof ai.limit !== "number") {
      if (text) text.textContent = "—";
      if (pill) pill.textContent = "AI —";
      if (fill) fill.style.width = "0%";
      return;
    }
    var remaining = Math.max(0, Number(ai.remaining) || 0);
    var limit = Math.max(1, Number(ai.limit) || 1);
    var used = Math.max(0, limit - remaining);
    if (text) text.textContent = remaining + " of " + limit + " left";
    if (fill) {
      fill.style.width = Math.min(100, Math.round((remaining / limit) * 100)) + "%";
      fill.className = "usage-fill" + (remaining === 0 ? " empty" : remaining <= Math.max(1, Math.round(limit * 0.2)) ? " low" : "");
    }
    if (pill) pill.textContent = remaining + "/" + limit + " AI left";
    var card = document.getElementById("usage-card");
    if (card) card.title = used + " of " + limit + " AI requests used today. Resets at midnight UTC.";
  }

  function setUsage(ai) {
    if (!ai) return;
    if (!state.ai) state.ai = { limit: 0, used: 0, remaining: 0, resets_at: "" };
    ["limit", "used", "remaining", "resets_at"].forEach(function (key) {
      if (ai[key] !== undefined) state.ai[key] = ai[key];
    });
    if (ai.remaining !== undefined && ai.used === undefined && ai.limit !== undefined) {
      state.ai.used = Math.max(0, ai.limit - ai.remaining);
    }
    if (ai.limit !== undefined && ai.used !== undefined && ai.remaining === undefined) {
      state.ai.remaining = Math.max(0, ai.limit - ai.used);
    }
    updateUsage();
  }

  function refreshSession() {
    return api("/api/session").then(function (data) {
      if (data.csrf_token) state.csrf = data.csrf_token;
      if (data.user) state.user = data.user;
      if (data.ai) setUsage(data.ai);
      return data;
    });
  }

  function api(path, options) {
    options = options || {};
    var headers = Object.assign({ "X-CSRF-Token": state.csrf }, options.headers || {});
    var body = options.body;
    if (body && !(body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(body);
    }
    return fetch(path, {
      method: options.method || "GET",
      headers: headers,
      body: body,
      credentials: "same-origin",
      cache: "no-store"
    }).catch(function () {
      throw makeErr("Could not reach BunkProof. Check your internet connection and try again.", "network", 0);
    }).then(function (res) {
      return res.text().then(function (text) {
        var data = {};
        if (text) { try { data = JSON.parse(text); } catch (_) { data = {}; } }
        if (!res.ok) {
          var message = data.error || (res.status === 413 ? "That file is too large. Upload a PDF under 10 MB." :
            res.status === 503 ? "BunkProof is unavailable right now. Please try again in a moment." :
            "Something went wrong. Please try again.");
          if (data.code === "ai_limit" && data.details) {
            setUsage({ limit: data.details.limit, remaining: 0, used: data.details.limit, resets_at: data.details.resets_at });
          }
          if (res.status === 401) {
            toast("Please create your free account to continue.", "error");
            setTimeout(function () { window.location.href = "/"; }, 1000);
          }
          throw makeErr(message, data.code, res.status);
        }
        return data;
      });
    });
  }

  function uploadPdf(file) {
    var fd = new FormData();
    fd.append("file", file);
    return api("/api/files/extract", { method: "POST", body: fd });
  }

  function copyText(text) {
    var fallback = function () {
      try {
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        var ok = document.execCommand("copy");
        document.body.removeChild(ta);
        toast(ok ? "Copied to clipboard." : "Could not copy. Select the text and copy it manually.", ok ? "success" : "error");
      } catch (_) {
        toast("Could not copy. Select the text and copy it manually.", "error");
      }
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { toast("Copied to clipboard.", "success"); }, fallback);
    } else {
      fallback();
    }
  }

  // Small markdown renderer. It escapes all HTML first, so model output cannot inject tags.
  function md(text) {
    var raw = String(text === null || text === undefined ? "" : text);
    var parts = raw.split(/```(?:[a-zA-Z0-9_+-]+)?\n?/);
    var html = "";
    parts.forEach(function (part, index) {
      if (index % 2 === 1) {
        html += "<pre><code>" + esc(part.replace(/\n$/, "")) + "</code></pre>";
        return;
      }
      var chunk = esc(part);
      chunk = chunk.replace(/^#{1,4}\s+(.+)$/gm, "<strong>$1</strong>");
      chunk = chunk.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
      chunk = chunk.replace(/`([^`\n]+)`/g, "<code>$1</code>");
      var lines = chunk.split("\n");
      var out = [];
      var inUl = false;
      var inOl = false;
      lines.forEach(function (line) {
        var ul = line.match(/^\s*[-*•]\s+(.*)$/);
        var ol = line.match(/^\s*\d+[.)]\s+(.*)$/);
        if (ul) {
          if (inOl) { out.push("</ol>"); inOl = false; }
          if (!inUl) { out.push("<ul>"); inUl = true; }
          out.push("<li>" + ul[1] + "</li>");
        } else if (ol) {
          if (inUl) { out.push("</ul>"); inUl = false; }
          if (!inOl) { out.push("<ol>"); inOl = true; }
          out.push("<li>" + ol[1] + "</li>");
        } else {
          if (inUl) { out.push("</ul>"); inUl = false; }
          if (inOl) { out.push("</ol>"); inOl = false; }
          out.push(line);
        }
      });
      if (inUl) out.push("</ul>");
      if (inOl) out.push("</ol>");
      var joined = out.join("\n");
      joined = joined.split(/\n{2,}/).map(function (block) {
        var trim = block.trim();
        if (!trim) return "";
        if (/^<(ul|ol|pre)/.test(trim)) return block;
        return "<p>" + block.replace(/\n/g, "<br>") + "</p>";
      }).join("");
      html += joined;
    });
    return html || "<p></p>";
  }

  function resultItemHtml(item) {
    var lines = '<p class="result-line ' + (item.is_correct ? "ok" : "bad") + '">Your answer: ' +
      esc(item.options[item.your_answer]) + (item.is_correct ? " ✓" : " ✗") + "</p>";
    if (!item.is_correct) {
      lines += '<p class="result-line ok">Correct answer: ' + esc(item.options[item.correct_answer]) + "</p>";
    }
    return '<div class="result-item ' + (item.is_correct ? "" : "wrong") + '">' +
      '<p class="result-q">' + item.number + ". " + esc(item.question) + "</p>" + lines +
      (item.explanation ? '<p class="result-explain">' + esc(item.explanation) + "</p>" : "") + "</div>";
  }

  function registerView(name, def) {
    views[name] = def;
  }

  function closeSidebar() {
    var sidebar = document.getElementById("sidebar");
    var overlay = document.getElementById("sidebar-overlay");
    if (sidebar) sidebar.classList.remove("open");
    if (overlay) overlay.classList.remove("open");
  }

  function go(view) {
    if (view === "home" || views[view]) { /* ok */ }
    trackRecent(view);
    if (!views[view]) view = "doubts";
    if (state.view && state.view !== view && views[state.view] && typeof views[state.view].leave === "function") {
      try { views[state.view].leave(); } catch (_) { /* ignore cleanup errors */ }
    }
    state.view = view;
    closeSidebar();
    var hash = "#" + view;
    if (window.location.hash !== hash) window.history.replaceState(null, "", hash);
    qsa(".nav-item").forEach(function (btn) {
      btn.classList.toggle("active", btn.getAttribute("data-view") === view);
    });
    var def = views[view];
    var title = document.getElementById("topbar-title");
    if (title) title.textContent = def.title || "BunkProof";
    var main = document.getElementById("main");
    if (!main) return;
    main.innerHTML = '<div class="loading-box"><span class="spinner"></span> Loading…</div>';
    window.scrollTo(0, 0);
    Promise.resolve().then(function () { return def.render(main); }).catch(function (err) {
      console.error(err);
      main.innerHTML = emptyState("⚠️", "Could not open this page", (err && err.message) || "Please try again.",
        '<button class="btn btn-primary" id="retry-view" type="button">Try again</button>');
      var retry = document.getElementById("retry-view");
      if (retry) retry.addEventListener("click", function () { go(view); });
    });
  }

  // Expose helpers for tools.js and inline view modules.
  Object.assign(BP, {
    esc: esc, val: val, qs: qs, qsa: qsa, api: api, toast: toast, go: go, md: md, setUsage: setUsage,
    updateUsage: updateUsage, refreshSession: refreshSession, uploadPdf: uploadPdf, copyText: copyText,
    emptyState: emptyState, setBusy: setBusy, showError: showError, fmtDate: fmtDate, fmtDayLabel: fmtDayLabel,
    timeLeft: timeLeft, resultItemHtml: resultItemHtml, registerView: registerView
  });

  // =====================================================================
  // 1. Doubts: multi-turn chat with a kept session id and optional PDF context
  // =====================================================================
  var d = { sessions: null, currentId: null, messages: [], pdf: null, pdfBusy: false, sending: false, draft: "", loaded: false, autoOpened: false };

  function doubtSessionTitle() {
    var found = (d.sessions || []).filter(function (s) { return s.id === d.currentId; })[0];
    return found ? found.title : "New doubt";
  }

  function paintDoubts(main) {
    main.innerHTML =
      '<div class="page-head"><div><h2 class="page-title">Doubts</h2><p class="page-sub">Ask anything. Attach a text PDF if you want help with its content. Your conversation stays here, so you can keep asking follow-up questions.</p></div>' +
      '<button id="new-doubt" class="btn btn-primary" type="button">＋ New doubt</button></div>' +
      '<div class="chat-layout">' +
        '<aside class="card card-pad chat-side"><p class="section-title">Past doubts</p><div class="stack-list" id="doubt-sessions">' +
          ((d.sessions || []).length ? d.sessions.map(function (s) {
            return '<button type="button" class="item-row clickable' + (s.id === d.currentId ? " active" : "") + '" data-session="' + esc(s.id) + '">' +
              '<span class="grow"><span class="item-title">' + esc(s.title) + '</span><span class="item-sub">' + (s.messages || []).length + ' messages · ' + esc(fmtDate(s.updated_at || s.created_at, true)) + "</span></span></button>";
          }).join("") : '<p class="hint">No doubts yet. Ask your first question.</p>') +
        "</div></aside>" +
        '<section class="card chat-panel">' +
          '<div class="chat-panel-head"><strong id="doubt-title">' + esc(doubtSessionTitle()) + '</strong>' +
            (d.currentId ? '<button id="delete-doubt" class="btn btn-sm btn-danger" type="button">Delete</button>' : "") +
          "</div>" +
          '<div class="chat-messages" id="chat-messages">' +
            (d.messages.length ? d.messages.map(function (m) {
              var role = m.role === "assistant" ? "assistant" : "user";
              return '<div class="msg ' + role + '"><span class="msg-role">' + (role === "assistant" ? "BunkProof Tutor" : "You") + '</span><div class="msg-bubble">' +
                md(m.content) + (m.pdf_name ? '<div class="msg-pdf-note">📄 ' + esc(m.pdf_name) + "</div>" : "") + "</div></div>";
            }).join("") :
              emptyState("💬", "Ask your first doubt", "Type a question below. You can also attach a text PDF. Example: “Explain the water cycle in simple words.”", "")) +
            (d.sending ? '<div class="msg assistant"><span class="msg-role">BunkProof Tutor</span><div class="msg-bubble typing" aria-label="Thinking"><i></i><i></i><i></i></div></div>' : "") +
          "</div>" +
          '<div class="chat-composer">' +
            '<div class="composer-tools">' +
              '<label class="btn btn-sm btn-secondary" for="doubt-pdf-input">' + (d.pdfBusy ? '<span class="spinner"></span> Reading PDF…' : "📎 Attach PDF") + "</label>" +
              '<input id="doubt-pdf-input" type="file" accept="application/pdf,.pdf" hidden>' +
              (d.pdf ? '<span class="pdf-chip"><span>📄 ' + esc(d.pdf.name) + " · " + d.pdf.text.length.toLocaleString() + ' chars</span><button id="remove-pdf" type="button" aria-label="Remove PDF">✕</button></span>' :
                '<span class="hint">Optional: ask about a text PDF (up to 10 MB).</span>') +
            "</div>" +
            '<div class="composer-row">' +
              '<textarea id="doubt-input" rows="1" maxlength="2000" placeholder="Ask a doubt… (Shift+Enter for a new line)" aria-label="Your doubt">' + esc(d.draft) + "</textarea>" +
              '<button id="doubt-send" class="btn btn-primary" type="button"' + (d.sending ? " disabled" : "") + ">" + (d.sending ? '<span class="spinner"></span> Sending' : "Send") + "</button>" +
            "</div>" +
            '<div id="doubt-error" class="form-error" role="alert" hidden style="margin:8px 0 0"></div>' +
          "</div>" +
        "</section>" +
      "</div>";

    var box = document.getElementById("chat-messages");
    if (box) box.scrollTop = box.scrollHeight;
    var input = document.getElementById("doubt-input");
    if (input) {
      var resize = function () { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 160) + "px"; };
      input.addEventListener("input", function () { d.draft = input.value; resize(); });
      input.addEventListener("keydown", function (event) {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
          event.preventDefault();
          sendDoubt();
        }
      });
      resize();
    }

    qsa("[data-session]", main).forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (d.sending) return toast("Please wait for the current answer.", "");
        var id = btn.getAttribute("data-session");
        var found = (d.sessions || []).filter(function (s) { return s.id === id; })[0];
        if (!found) return;
        d.currentId = id;
        d.messages = found.messages || [];
        d.pdf = null;
        d.draft = "";
        paintDoubts(main);
      });
    });
    var newBtn = document.getElementById("new-doubt");
    if (newBtn) newBtn.addEventListener("click", function () {
      if (d.sending) return toast("Please wait for the current answer.", "");
      d.currentId = null; d.messages = []; d.pdf = null; d.draft = "";
      paintDoubts(main);
      var inputEl = document.getElementById("doubt-input");
      if (inputEl) inputEl.focus();
    });
    var delBtn = document.getElementById("delete-doubt");
    if (delBtn) delBtn.addEventListener("click", function () {
      if (!d.currentId) return;
      if (!window.confirm("Delete this doubt conversation? This cannot be undone.")) return;
      var id = d.currentId;
      delBtn.disabled = true;
      api("/api/doubts/" + encodeURIComponent(id), { method: "DELETE" }).then(function () {
        d.sessions = (d.sessions || []).filter(function (s) { return s.id !== id; });
        d.currentId = null; d.messages = []; d.pdf = null; d.draft = "";
        paintDoubts(main);
        toast("Doubt deleted.", "success");
      }).catch(function (err) { toast(err.message, "error"); delBtn.disabled = false; });
    });
    var fileInput = document.getElementById("doubt-pdf-input");
    if (fileInput) fileInput.addEventListener("change", function () {
      var file = fileInput.files && fileInput.files[0];
      if (!file) return;
      d.pdfBusy = true;
      paintDoubts(main);
      uploadPdf(file).then(function (res) {
        d.pdfBusy = false;
        d.pdf = { name: res.filename, text: res.text };
        paintDoubts(main);
        toast("PDF attached. Ask your question below.", "success");
      }).catch(function (err) {
        d.pdfBusy = false;
        paintDoubts(main);
        toast(err.message, "error");
      });
    });
    var removePdf = document.getElementById("remove-pdf");
    if (removePdf) removePdf.addEventListener("click", function () { d.pdf = null; paintDoubts(main); });
    var sendBtn = document.getElementById("doubt-send");
    if (sendBtn) sendBtn.addEventListener("click", sendDoubt);
  }

  function sendDoubt() {
    var main = document.getElementById("main");
    if (!main || d.sending) return;
    var text = (d.draft || "").trim();
    if (!text) { showError("doubt-error", "Type your question first."); return; }
    var pdf = d.pdf;
    d.sending = true;
    d.draft = "";
    d.messages = d.messages.concat([{ role: "user", content: text, ...(pdf ? { pdf_name: pdf.name } : {}) }]);
    d.pdf = null;
    paintDoubts(main);
    api("/api/doubts/chat", {
      method: "POST",
      body: { message: text, session_id: d.currentId, ...(pdf ? { pdf_context: { name: pdf.name, text: pdf.text } } : {}) }
    }).then(function (data) {
      d.sending = false;
      d.currentId = data.session_id;
      d.messages = data.messages || [];
      if (data.ai) setUsage(data.ai);
      return api("/api/doubts").then(function (list) {
        d.sessions = list.sessions || [];
      }).catch(function () {}).then(function () {
        paintDoubts(main);
        var inputEl = document.getElementById("doubt-input");
        if (inputEl) inputEl.focus();
      });
    }).catch(function (err) {
      d.sending = false;
      d.messages = d.messages.slice(0, -1);
      if (!d.draft) d.draft = text;
      if (pdf && !d.pdf) d.pdf = pdf;
      paintDoubts(main);
      showError("doubt-error", err.message);
      toast(err.message, "error");
    });
  }

  registerView("doubts", {
    title: "Doubts",
    render: function (main) {
      var qa = window.sessionStorage.getItem("bp_quick_ask");
      if (qa) { d.draft = qa; window.sessionStorage.removeItem("bp_quick_ask"); }
      if (!d.loaded) main.innerHTML = '<div class="loading-box"><span class="spinner"></span> Loading your doubts…</div>';
      return api("/api/doubts").then(function (data) {
        d.sessions = data.sessions || [];
        d.loaded = true;
        if (!d.autoOpened) {
          d.autoOpened = true;
          if (d.sessions.length && !d.currentId) {
            d.currentId = d.sessions[0].id;
            d.messages = d.sessions[0].messages || [];
          }
        }
        paintDoubts(main);
      });
    }
  });

  // =====================================================================
  // 2. Notes (with PDF import)
  // =====================================================================
  var n = { notes: null, editingId: null, title: "", content: "", search: "", pdfBusy: false, saving: false };

  function noteListHtml() {
    var query = (n.search || "").trim().toLowerCase();
    var list = (n.notes || []).filter(function (note) {
      return !query || (note.title + " " + note.content).toLowerCase().indexOf(query) !== -1;
    });
    if (!(n.notes || []).length) {
      return '<div style="grid-column:1/-1">' + emptyState("📝", "No notes yet", "Write your first note on the left, or import a text PDF to turn it into an editable note.", "") + "</div>";
    }
    if (!list.length) return '<p class="hint" style="grid-column:1/-1">No notes match your search.</p>';
    return list.map(function (note) {
      var preview = String(note.content || "").replace(/\s+/g, " ").slice(0, 280);
      return '<article class="card note-card"><h3>' + esc(note.title) + '</h3><p class="note-preview">' + esc(preview) + (String(note.content || "").length > 280 ? "…" : "") + "</p>" +
        '<p class="note-meta">Updated ' + esc(fmtDate(note.updated_at, true)) + "</p>" +
        '<div class="note-actions"><button class="btn btn-sm btn-secondary" type="button" data-edit="' + esc(note.id) + '">Edit</button>' +
        '<button class="btn btn-sm btn-danger" type="button" data-del="' + esc(note.id) + '">Delete</button></div></article>';
    }).join("");
  }

  function paintNotes(main) {
    var editing = !!n.editingId;
    main.innerHTML =
      '<div class="page-head"><div><h2 class="page-title">Notes</h2><p class="page-sub">Write notes by hand or import a text PDF. Your notes are saved to your account, so they stay after you close the tab.</p></div></div>' +
      '<div class="split">' +
        '<section class="card card-pad">' +
          '<h3 class="section-title" id="note-form-title">' + (editing ? "Edit note" : "New note") + "</h3>" +
          '<form id="note-form" novalidate>' +
            '<div class="field"><label for="note-title">Title (optional)</label><input id="note-title" type="text" maxlength="100" placeholder="e.g. Cell division" value="' + esc(n.title) + '"></div>' +
            '<div class="field"><label for="note-content">Note</label><textarea id="note-content" rows="11" maxlength="20000" placeholder="Write or paste your notes here…">' + esc(n.content) + "</textarea></div>" +
            '<div class="row-wrap" style="margin-bottom:12px">' +
              '<label class="btn btn-sm btn-secondary" for="note-pdf-input">' + (n.pdfBusy ? '<span class="spinner"></span> Reading PDF…' : "📄 Import PDF") + "</label>" +
              '<input id="note-pdf-input" type="file" accept="application/pdf,.pdf" hidden>' +
              '<span class="hint">Text PDFs up to 10 MB. The text is added to the note.</span>' +
            "</div>" +
            '<div id="note-error" class="form-error" role="alert" hidden></div>' +
            '<div class="form-actions"><button id="note-save" class="btn btn-primary" type="submit">' + (editing ? "Save changes" : "Save note") + "</button>" +
              (editing ? '<button id="note-cancel" class="btn btn-secondary" type="button">Cancel</button>' : "") + "</div>" +
          "</form>" +
        "</section>" +
        "<section>" +
          '<div class="between" style="margin-bottom:10px"><h3 class="section-title mb-0">Your notes (' + (n.notes || []).length + ')</h3>' +
          '<input id="note-search" type="search" placeholder="Search notes…" value="' + esc(n.search) + '" style="max-width:240px" aria-label="Search notes"></div>' +
          '<div class="grid grid-2" id="note-list">' + noteListHtml() + "</div>" +
        "</section>" +
      "</div>";

    var titleEl = document.getElementById("note-title");
    var contentEl = document.getElementById("note-content");
    if (titleEl) titleEl.addEventListener("input", function () { n.title = titleEl.value; });
    if (contentEl) contentEl.addEventListener("input", function () { n.content = contentEl.value; });
    var searchEl = document.getElementById("note-search");
    if (searchEl) searchEl.addEventListener("input", function () {
      n.search = searchEl.value;
      var listEl = document.getElementById("note-list");
      if (listEl) listEl.innerHTML = noteListHtml();
    });
    var form = document.getElementById("note-form");
    if (form) form.addEventListener("submit", function (event) {
      event.preventDefault();
      if (n.saving) return;
      n.title = titleEl ? titleEl.value : "";
      n.content = contentEl ? contentEl.value : "";
      if (!n.content.trim()) { showError("note-error", "Write some note content first."); return; }
      showError("note-error", "");
      var btn = document.getElementById("note-save");
      n.saving = true;
      setBusy(btn, true, "Saving…");
      var editingId = n.editingId;
      var req = editingId ? api("/api/notes/" + encodeURIComponent(editingId), { method: "PATCH", body: { title: n.title, content: n.content } }) :
        api("/api/notes", { method: "POST", body: { title: n.title, content: n.content } });
      req.then(function () {
        return api("/api/notes").then(function (data) {
          n.notes = data.notes || [];
          n.editingId = null; n.title = ""; n.content = ""; n.saving = false;
          paintNotes(main);
          toast(editingId ? "Note updated." : "Note saved.", "success");
        });
      }).catch(function (err) {
        n.saving = false;
        setBusy(btn, false);
        showError("note-error", err.message);
        toast(err.message, "error");
      });
    });
    var cancelBtn = document.getElementById("note-cancel");
    if (cancelBtn) cancelBtn.addEventListener("click", function () {
      n.editingId = null; n.title = ""; n.content = ""; paintNotes(main);
    });
    var fileInput = document.getElementById("note-pdf-input");
    if (fileInput) fileInput.addEventListener("change", function () {
      var file = fileInput.files && fileInput.files[0];
      if (!file) return;
      n.pdfBusy = true;
      paintNotes(main);
      uploadPdf(file).then(function (res) {
        n.pdfBusy = false;
        n.content = (n.content.trim() ? n.content.trim() + "\n\n" : "") + res.text;
        if (!n.title.trim()) n.title = res.filename.replace(/\.pdf$/i, "");
        paintNotes(main);
        toast("PDF imported" + (res.truncated ? " (shortened to fit)" : "") + ". Review the text and save your note.", "success");
      }).catch(function (err) {
        n.pdfBusy = false;
        paintNotes(main);
        var errEl = document.getElementById("note-error");
        if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
        toast(err.message, "error");
      });
    });
    var listEl = document.getElementById("note-list");
    if (listEl) listEl.addEventListener("click", function (event) {
      var editBtn = event.target.closest("[data-edit]");
      var delBtn = event.target.closest("[data-del]");
      if (editBtn) {
        var note = (n.notes || []).filter(function (x) { return x.id === editBtn.getAttribute("data-edit"); })[0];
        if (!note) return;
        n.editingId = note.id; n.title = note.title; n.content = note.content;
        paintNotes(main);
        window.scrollTo(0, 0);
        var t = document.getElementById("note-title");
        if (t) t.focus();
      } else if (delBtn) {
        var id = delBtn.getAttribute("data-del");
        if (!window.confirm("Delete this note? This cannot be undone.")) return;
        delBtn.disabled = true;
        api("/api/notes/" + encodeURIComponent(id), { method: "DELETE" }).then(function () {
          return api("/api/notes").then(function (data) {
            n.notes = data.notes || [];
            if (n.editingId === id) { n.editingId = null; n.title = ""; n.content = ""; }
            paintNotes(main);
            toast("Note deleted.", "success");
          });
        }).catch(function (err) { toast(err.message, "error"); delBtn.disabled = false; });
      }
    });
  }

  registerView("notes", {
    title: "Notes",
    render: function (main) {
      if (n.notes === null) main.innerHTML = '<div class="loading-box"><span class="spinner"></span> Loading your notes…</div>';
      return api("/api/notes").then(function (data) {
        n.notes = data.notes || [];
        if (n.editingId && !n.notes.some(function (x) { return x.id === n.editingId; })) {
          n.editingId = null; n.title = ""; n.content = "";
        }
        paintNotes(main);
      });
    }
  });

  // =====================================================================
  // 3. Flashcards
  // =====================================================================
  var f = { sets: null, currentId: null, index: 0, flipped: false, topic: "", notes: "", count: "8" };

  function paintFlashcards(main) {
    var set = (f.sets || []).filter(function (s) { return s.id === f.currentId; })[0] || null;
    var cards = set ? (set.cards || []) : [];
    if (f.index >= cards.length) f.index = 0;
    var card = cards[f.index] || null;
    main.innerHTML =
      '<div class="page-head"><div><h2 class="page-title">Flashcards</h2><p class="page-sub">Make a deck from any topic or from your notes. Click a card to flip it, then move through the deck.</p></div></div>' +
      '<div class="split-wide">' +
        '<section class="stack">' +
          '<form class="card card-pad" id="fc-form" novalidate>' +
            '<h3 class="section-title">Make flashcards</h3>' +
            '<div class="field"><label for="fc-topic">Topic</label><input id="fc-topic" type="text" maxlength="100" placeholder="e.g. Human digestive system" value="' + esc(f.topic) + '"></div>' +
            '<div class="field"><label for="fc-count">How many cards?</label><select id="fc-count"><option value="5"' + (f.count === "5" ? " selected" : "") + '>5 cards</option><option value="8"' + (f.count === "8" ? " selected" : "") + '>8 cards</option><option value="10"' + (f.count === "10" ? " selected" : "") + '>10 cards</option></select></div>' +
            '<div class="field"><label for="fc-notes">Your notes (optional)</label><textarea id="fc-notes" rows="4" maxlength="6000" placeholder="Paste notes here to make cards from your own material…">' + esc(f.notes) + "</textarea></div>" +
            '<div id="fc-error" class="form-error" role="alert" hidden></div>' +
            '<button id="fc-generate" class="btn btn-primary btn-block" type="submit">✨ Generate flashcards</button>' +
            '<p class="hint" style="margin-top:8px">Uses 1 AI request. Results are saved to your account.</p>' +
          "</form>" +
          '<div class="card card-pad"><h3 class="section-title">Your sets (' + (f.sets || []).length + ')</h3><div class="set-list" id="fc-sets">' +
            ((f.sets || []).length ? f.sets.map(function (s) {
              return '<div class="row" style="align-items:stretch"><button type="button" class="item-row clickable grow' + (s.id === f.currentId ? " active" : "") + '" data-set="' + esc(s.id) + '">' +
                '<span class="grow"><span class="item-title">' + esc(s.title) + '</span><span class="item-sub">' + (s.cards || []).length + " cards</span></span></button>" +
                '<button type="button" class="icon-btn" data-del-set="' + esc(s.id) + '" title="Delete set" aria-label="Delete set" style="color:#c53048">🗑</button></div>';
            }).join("") : '<p class="hint">No flashcard sets yet. Generate your first one.</p>') +
          "</div></div>" +
        "</section>" +
        "<section>" +
          (set && card ?
            '<div class="card card-pad">' +
              '<div class="between" style="margin-bottom:14px"><div><h3 class="mb-0">' + esc(set.title) + '</h3><p class="item-sub">Click a card to flip it</p></div><span class="badge badge-indigo">' + (f.index + 1) + " / " + cards.length + "</span></div>" +
              '<div class="flashcard-stage">' +
                '<div class="flashcard' + (f.flipped ? " flipped" : "") + '" id="fc-card" role="button" tabindex="0" aria-label="Flip flashcard">' +
                  '<div class="flashcard-inner">' +
                    '<div class="flashcard-face flashcard-front"><small>Question</small><p>' + esc(card.front) + "</p></div>" +
                    '<div class="flashcard-face flashcard-back"><small>Answer</small><p>' + esc(card.back) + "</p></div>" +
                  "</div>" +
                "</div>" +
                '<div class="flashcard-controls"><button id="fc-prev" class="btn btn-secondary btn-sm" type="button">← Previous</button>' +
                  '<span class="card-count">' + (f.index + 1) + " of " + cards.length + '</span>' +
                  '<button id="fc-next" class="btn btn-secondary btn-sm" type="button">Next →</button></div>' +
                '<button id="fc-flip" class="btn btn-ghost btn-sm" type="button">Flip card</button>' +
              "</div>" +
            "</div>" :
            emptyState("🃏", "No flashcards to show", "Generate a set on the left. Keep the topic small, like “Parts of a plant cell”, for better cards.", "")) +
        "</section>" +
      "</div>";

    var topicEl = document.getElementById("fc-topic");
    var notesEl = document.getElementById("fc-notes");
    var countEl = document.getElementById("fc-count");
    if (topicEl) topicEl.addEventListener("input", function () { f.topic = topicEl.value; });
    if (notesEl) notesEl.addEventListener("input", function () { f.notes = notesEl.value; });
    if (countEl) countEl.addEventListener("change", function () { f.count = countEl.value; });
    var form = document.getElementById("fc-form");
    if (form) form.addEventListener("submit", function (event) {
      event.preventDefault();
      f.topic = topicEl ? topicEl.value.trim() : "";
      f.notes = notesEl ? notesEl.value : "";
      f.count = countEl ? countEl.value : "8";
      if (f.topic.length < 2) { showError("fc-error", "Enter a topic with at least 2 characters."); return; }
      showError("fc-error", "");
      var btn = document.getElementById("fc-generate");
      setBusy(btn, true, "Making cards…");
      api("/api/flashcards/generate", { method: "POST", body: { topic: f.topic, notes: f.notes, count: Number(f.count) } }).then(function (data) {
        f.sets = [data.set].concat(f.sets || []);
        f.currentId = data.set.id; f.index = 0; f.flipped = false;
        if (data.ai) setUsage(data.ai);
        paintFlashcards(main);
        toast("Flashcards ready. Click a card to flip it.", "success");
      }).catch(function (err) {
        setBusy(btn, false);
        showError("fc-error", err.message);
        toast(err.message, "error");
      });
    });

    var setsEl = document.getElementById("fc-sets");
    if (setsEl) setsEl.addEventListener("click", function (event) {
      var delBtn = event.target.closest("[data-del-set]");
      if (delBtn) {
        var delId = delBtn.getAttribute("data-del-set");
        if (!window.confirm("Delete this flashcard set?")) return;
        api("/api/flashcards/" + encodeURIComponent(delId), { method: "DELETE" }).then(function () {
          f.sets = (f.sets || []).filter(function (s) { return s.id !== delId; });
          if (f.currentId === delId) { f.currentId = f.sets.length ? f.sets[0].id : null; f.index = 0; f.flipped = false; }
          paintFlashcards(main);
          toast("Flashcard set deleted.", "success");
        }).catch(function (err) { toast(err.message, "error"); });
        return;
      }
      var btn = event.target.closest("[data-set]");
      if (btn) {
        f.currentId = btn.getAttribute("data-set"); f.index = 0; f.flipped = false;
        paintFlashcards(main);
      }
    });

    if (set && card) {
      var flip = function () {
        f.flipped = !f.flipped;
        var cardEl = document.getElementById("fc-card");
        if (cardEl) cardEl.classList.toggle("flipped", f.flipped);
      };
      var cardEl = document.getElementById("fc-card");
      if (cardEl) {
        cardEl.addEventListener("click", flip);
        cardEl.addEventListener("keydown", function (event) {
          if (event.key === "Enter" || event.key === " ") { event.preventDefault(); flip(); }
        });
      }
      var flipBtn = document.getElementById("fc-flip");
      if (flipBtn) flipBtn.addEventListener("click", flip);
      var move = function (delta) {
        f.index = (f.index + delta + cards.length) % cards.length;
        f.flipped = false;
        var y = window.scrollY;
        paintFlashcards(main);
        window.scrollTo(0, y);
      };
      var prevBtn = document.getElementById("fc-prev");
      var nextBtn = document.getElementById("fc-next");
      if (prevBtn) prevBtn.addEventListener("click", function () { move(-1); });
      if (nextBtn) nextBtn.addEventListener("click", function () { move(1); });
    }
  }

  registerView("flashcards", {
    title: "Flashcards",
    render: function (main) {
      if (f.sets === null) main.innerHTML = '<div class="loading-box"><span class="spinner"></span> Loading flashcards…</div>';
      return api("/api/flashcards").then(function (data) {
        f.sets = data.sets || [];
        if (!f.currentId || !f.sets.some(function (s) { return s.id === f.currentId; })) {
          f.currentId = f.sets.length ? f.sets[0].id : null;
          f.index = 0; f.flipped = false;
        }
        paintFlashcards(main);
      });
    }
  });

  // =====================================================================
  // 4. Quizzes
  // =====================================================================
  var q = { quiz: null, index: 0, answers: [], result: null, topic: "", difficulty: "medium", count: "5" };

  function paintQuizzes(main) {
    if (!q.quiz) {
      main.innerHTML =
        '<div class="page-head"><div><h2 class="page-title">Quizzes</h2><p class="page-sub">Practice with AI-made multiple-choice questions. Your score and mistakes feed your Weak Topic Map automatically.</p></div></div>' +
        '<div class="quiz-shell"><form class="card card-pad" id="quiz-form" novalidate>' +
          '<div class="field"><label for="quiz-topic">Topic</label><input id="quiz-topic" type="text" maxlength="100" placeholder="e.g. Newton\'s laws of motion" value="' + esc(q.topic) + '"></div>' +
          '<div class="form-row"><div class="field"><label for="quiz-difficulty">Difficulty</label><select id="quiz-difficulty">' +
            ["easy", "medium", "hard"].map(function (x) { return '<option value="' + x + '"' + (q.difficulty === x ? " selected" : "") + ">" + x.charAt(0).toUpperCase() + x.slice(1) + "</option>"; }).join("") +
          '</select></div><div class="field"><label for="quiz-count">Questions</label><select id="quiz-count">' +
            ["5", "8", "10"].map(function (x) { return '<option value="' + x + '"' + (q.count === x ? " selected" : "") + ">" + x + " questions</option>"; }).join("") +
          "</select></div></div>" +
          '<div id="quiz-error" class="form-error" role="alert" hidden></div>' +
          '<button id="quiz-generate" class="btn btn-primary btn-block" type="submit">✨ Generate quiz</button>' +
          '<p class="hint" style="margin-top:10px">Uses 1 AI request. Take the quiz to update your Weak Topic Map.</p>' +
        "</form></div>";
      var topicEl = document.getElementById("quiz-topic");
      var diffEl = document.getElementById("quiz-difficulty");
      var countEl = document.getElementById("quiz-count");
      if (topicEl) topicEl.addEventListener("input", function () { q.topic = topicEl.value; });
      if (diffEl) diffEl.addEventListener("change", function () { q.difficulty = diffEl.value; });
      if (countEl) countEl.addEventListener("change", function () { q.count = countEl.value; });
      var form = document.getElementById("quiz-form");
      if (form) form.addEventListener("submit", function (event) {
        event.preventDefault();
        q.topic = topicEl ? topicEl.value.trim() : "";
        q.difficulty = diffEl ? diffEl.value : "medium";
        q.count = countEl ? countEl.value : "5";
        if (q.topic.length < 2) { showError("quiz-error", "Enter a topic with at least 2 characters."); return; }
        showError("quiz-error", "");
        var btn = document.getElementById("quiz-generate");
        setBusy(btn, true, "Writing questions…");
        api("/api/quizzes/generate", { method: "POST", body: { topic: q.topic, difficulty: q.difficulty, count: Number(q.count) } }).then(function (data) {
          q.quiz = data.quiz; q.index = 0; q.answers = []; q.result = null;
          if (data.ai) setUsage(data.ai);
          paintQuizzes(main);
        }).catch(function (err) {
          setBusy(btn, false);
          showError("quiz-error", err.message);
          toast(err.message, "error");
        });
      });
      return;
    }

    if (q.result) {
      var res = q.result;
      var msg = res.percent >= 80 ? "Great work! You know this topic well." : res.percent >= 50 ? "Good effort. Review the misses below." : "Keep practicing. The Weak Topic Map can help you focus.";
      main.innerHTML =
        '<div class="quiz-shell"><div class="card card-pad">' +
          '<div class="result-hero"><p class="result-score">' + res.correct + " / " + res.total + "</p><p>" + res.percent + "% · " + esc(msg) + "</p></div>" +
          '<div class="row-wrap" style="justify-content:center;margin-bottom:18px"><button id="quiz-again" class="btn btn-primary" type="button">Try another quiz</button>' +
          '<button id="quiz-weak" class="btn btn-secondary" type="button">Open Weak Topic Map</button></div>' +
          '<div class="result-list">' + (res.results || []).map(resultItemHtml).join("") + "</div>" +
        "</div></div>";
      var again = document.getElementById("quiz-again");
      if (again) again.addEventListener("click", function () { q.quiz = null; q.result = null; q.answers = []; q.index = 0; paintQuizzes(main); });
      var weak = document.getElementById("quiz-weak");
      if (weak) weak.addEventListener("click", function () { go("weak-topics"); });
      return;
    }

    var quiz = q.quiz;
    var total = quiz.questions.length;
    var index = q.index;
    var question = quiz.questions[index];
    var selected = q.answers[index];
    main.innerHTML =
      '<div class="quiz-shell"><div class="card card-pad">' +
        '<div class="quiz-progress"><span>Question ' + (index + 1) + " of " + total + "</span><span>" + esc(quiz.topic) + " · " + esc(quiz.difficulty) + "</span></div>" +
        '<div class="progress"><div class="progress-fill" style="width:' + Math.round(((index + 1) / total) * 100) + '%"></div></div>' +
        '<p class="question-text">' + esc(question.question) + "</p>" +
        '<div class="options" id="quiz-options" role="radiogroup">' +
          question.options.map(function (opt, idx) {
            return '<label class="option' + (selected === idx ? " selected" : "") + '"><input type="radio" name="quiz-option" value="' + idx + '"' + (selected === idx ? " checked" : "") + '><span class="option-letter">' + "ABCD"[idx] + '</span><span>' + esc(opt) + "</span></label>";
          }).join("") +
        "</div>" +
        '<div class="quiz-nav"><button id="quiz-back" class="btn btn-secondary" type="button"' + (index === 0 ? " disabled" : "") + ">← Back</button>" +
          (index === total - 1 ?
            '<button id="quiz-submit" class="btn btn-primary" type="button"' + (selected === undefined ? " disabled" : "") + ">Submit quiz</button>" :
            '<button id="quiz-next" class="btn btn-primary" type="button"' + (selected === undefined ? " disabled" : "") + ">Next →</button>") +
        "</div>" +
        '<div id="quiz-error" class="form-error" role="alert" hidden style="margin-top:10px"></div>' +
      "</div></div>";

    var optionsEl = document.getElementById("quiz-options");
    if (optionsEl) optionsEl.addEventListener("change", function (event) {
      if (event.target && event.target.name === "quiz-option") {
        q.answers[index] = Number(event.target.value);
        qsa(".option", optionsEl).forEach(function (label, idx) { label.classList.toggle("selected", idx === q.answers[index]); });
        var nextBtn = document.getElementById("quiz-next") || document.getElementById("quiz-submit");
        if (nextBtn) nextBtn.disabled = false;
      }
    });
    var back = document.getElementById("quiz-back");
    if (back) back.addEventListener("click", function () { if (q.index > 0) { q.index -= 1; paintQuizzes(main); } });
    var next = document.getElementById("quiz-next");
    if (next) next.addEventListener("click", function () {
      if (q.answers[q.index] === undefined) { showError("quiz-error", "Choose an answer first."); return; }
      q.index += 1;
      paintQuizzes(main);
    });
    var submit = document.getElementById("quiz-submit");
    if (submit) submit.addEventListener("click", function () {
      if (q.answers.length !== total || q.answers.some(function (a) { return a === undefined; })) {
        showError("quiz-error", "Answer every question before you submit the quiz.");
        return;
      }
      setBusy(submit, true, "Checking answers…");
      api("/api/quizzes/" + encodeURIComponent(quiz.id) + "/submit", { method: "POST", body: { answers: q.answers } }).then(function (data) {
        q.result = data;
        paintQuizzes(main);
      }).catch(function (err) {
        setBusy(submit, false);
        showError("quiz-error", err.message);
        toast(err.message, "error");
      });
    });
  }

  registerView("quizzes", {
    title: "Quizzes",
    render: function (main) { paintQuizzes(main); }
  });

  // =====================================================================
  // 5. Weak Topic Map
  // =====================================================================
  registerView("weak-topics", {
    title: "Weak Topic Map",
    render: function (main) {
      main.innerHTML = '<div class="loading-box"><span class="spinner"></span> Building your topic map…</div>';
      return api("/api/weak-topics").then(function (data) {
        var topics = data.topics || [];
        var summary = data.summary || { red: 0, yellow: 0, green: 0 };
        var head =
          '<div class="page-head"><div><h2 class="page-title">Weak Topic Map</h2><p class="page-sub">See which topics are strong and which need revision. The map uses your quiz and Quiz Battle mistakes.</p></div>' +
          '<button id="weak-take-quiz" class="btn btn-primary" type="button">Take a quiz</button></div>';
        if (!topics.length) {
          main.innerHTML = head + emptyState("🗺️", "No topic data yet", "Take a quiz or finish a Quiz Battle. Wrong answers turn red on your map, and the map gets greener as you improve.", '<button id="weak-empty-quiz" class="btn btn-primary" type="button">Take your first quiz</button>');
          var b1 = document.getElementById("weak-take-quiz");
          var b2 = document.getElementById("weak-empty-quiz");
          if (b1) b1.addEventListener("click", function () { go("quizzes"); });
          if (b2) b2.addEventListener("click", function () { go("quizzes"); });
          return;
        }
        var summaryHtml = '<div class="card card-pad" style="margin-bottom:16px"><div class="between"><div class="row-wrap">' +
          '<span class="badge badge-red">● ' + summary.red + " needs work</span>" +
          '<span class="badge badge-yellow">● ' + summary.yellow + " getting there</span>" +
          '<span class="badge badge-green">● ' + summary.green + " strong</span></div>" +
          '<div class="legend"><span class="legend-item"><i class="legend-dot dot-red"></i> Below 50%</span><span class="legend-item"><i class="legend-dot dot-yellow"></i> 50–79%</span><span class="legend-item"><i class="legend-dot dot-green"></i> 80% and above</span></div>' +
          '</div><p class="hint" style="margin-top:10px">Based on your latest ' + (summary.attempts || 0) + ' quiz attempt' + (summary.attempts === 1 ? "" : "s") + '. Red topics are the best place to start.</p></div>';
        var cards = topics.map(function (t) {
          var badge = t.level === "red" ? "badge-red" : t.level === "yellow" ? "badge-yellow" : "badge-green";
          var mistakes = (t.mistakes || []).length ?
            '<ul class="mistake-list">' + t.mistakes.map(function (m) {
              return "<li><strong>" + esc(m.question) + "</strong>You: " + esc(m.your_answer) + "<span>Correct: " + esc(m.correct_answer) + "</span></li>";
            }).join("") + "</ul>" : '<p class="hint" style="margin:10px 0 0">No recent mistakes. Keep it up!</p>';
          return '<article class="topic-card ' + esc(t.level) + '"><div class="topic-head"><h3>' + esc(t.topic) + '</h3><span class="badge ' + badge + '">' + esc(t.label) + "</span></div>" +
            '<div class="topic-accuracy">' + t.accuracy + '%</div><p class="topic-meta">' + t.correct + " of " + t.total + " correct · " + t.attempts + " attempt" + (t.attempts === 1 ? "" : "s") + "</p>" + mistakes + "</article>";
        }).join("");
        main.innerHTML = head + summaryHtml + '<div class="weak-grid">' + cards + "</div>";
        var btn = document.getElementById("weak-take-quiz");
        if (btn) btn.addEventListener("click", function () { go("quizzes"); });
      });
    }
  });

  // =====================================================================
  // 0. Home dashboard (Bento)
  // =====================================================================
  var homeFilter = "All";
  var recentViews = [];
  var toolMeta = {
    doubts: { name: "Ask a doubt", desc: "AI Tutor & PDF Q&A", cat: "study", view: "doubts", badge: "Study" },
    notes: { name: "Notes", desc: "Write and import PDFs", cat: "study", view: "notes", badge: "Study" },
    flashcards: { name: "Flashcards", desc: "Generate study cards", cat: "study", view: "flashcards", badge: "Study" },
    quizzes: { name: "Quiz me", desc: "Practice MCQs", cat: "exam", view: "quizzes", badge: "Exam Prep" },
    "exam-rescue": { name: "Exam Rescue", desc: "Daily syllabus planner", cat: "exam", view: "exam-rescue", badge: "Exam Prep" },
    viva: { name: "Viva Simulator", desc: "Strict examiner practice", cat: "exam", view: "viva", badge: "Exam Prep" },
    "weak-topics": { name: "Weak Topic Map", desc: "Track weak areas", cat: "exam", view: "weak-topics", badge: "Exam Prep" },
    battle: { name: "Quiz Battle", desc: "Race friends live", cat: "exam", view: "battle", badge: "Exam Prep" },
    flowcharts: { name: "Flowchart maker", desc: "Turn text to diagrams", cat: "coding", view: "flowcharts", badge: "Coding" },
    "code-builder": { name: "Code Builder", desc: "Generate small projects", cat: "coding", view: "code-builder", badge: "Coding" },
    attendance: { name: "Can I bunk?", desc: "Smart attendance tracker", cat: "life", view: "attendance", badge: "Daily Life" },
    planner: { name: "Focus", desc: "Pomodoro & deadlines", cat: "life", view: "planner", badge: "Daily Life" }
  };
  var catLabel = { study: "Study", exam: "Exam Prep", coding: "Coding", life: "Daily Life" };
  var catClass = { study: "study", exam: "exam", coding: "coding", life: "life" };
  var filterMap = { "Exam Prep": "exam", "Daily Life": "life", "Coding": "coding" };

  function trackRecent(view) {
    if (!toolMeta[view]) return;
    recentViews = [view].concat(recentViews.filter(function (v) { return v !== view; })).slice(0, 8);
  }

  function paintHome(main) {
    var user = state.user || {};
    var name = (user.name || "Student").trim();
    // Title Case
    name = name.split(/\s+/).map(function (w) { return w.charAt(0).toUpperCase() + w.slice(1).toLowerCase(); }).join(" ");
    var featured = [
      { view: "doubts", cls: "blue", cat: "Study", title: "Ask a doubt: AI Tutor & PDF Q&A", bar: 70, btn: "Open" },
      { view: "exam-rescue", cls: "coral", cat: "Exam Prep", title: "Exam Rescue: Daily Syllabus Planner", bar: 55, btn: "Continue" },
      { view: "attendance", cls: "black", cat: "Daily Life", title: "Can I bunk?: Smart Attendance Tracker", bar: 40, btn: "Check" }
    ];

    var filter = homeFilter;
    var featuredHtml = featured.map(function (fc) {
      var catKey = fc.cat === "Study" ? "study" : fc.cat === "Exam Prep" ? "exam" : fc.cat === "Daily Life" ? "life" : "coding";
      var show = true;
      if (filter === "Recently Used") show = recentViews.indexOf(fc.view) !== -1;
      else if (filter !== "All") {
        var pillCat = filterMap[filter];
        show = (pillCat === catKey);
      }
      if (!show) return "";
      return '<div class="featured-card ' + fc.cls + '">' +
        '<span class="feat-cat">' + esc(fc.cat) + '</span>' +
        '<h3 class="feat-title">' + esc(fc.title) + '</h3>' +
        '<div class="feat-bar"><div style="width:' + fc.bar + '%"></div></div>' +
        '<div class="feat-foot"><button class="feat-btn" data-go="' + fc.view + '" type="button">' + esc(fc.btn) + '</button></div>' +
      '</div>';
    }).join("");

    // bottom list tools (remaining 9)
    var remainingKeys = ["notes", "flashcards", "quizzes", "viva", "weak-topics", "battle", "flowcharts", "code-builder", "planner"];
    var listHtml = remainingKeys.map(function (key) {
      var m = toolMeta[key];
      if (!m) return "";
      var show = true;
      if (filter === "Recently Used") show = recentViews.indexOf(m.view) !== -1;
      else if (filter !== "All") {
        var pillCat = filterMap[filter];
        show = (pillCat === m.cat);
      }
      if (!show) return "";
      return '<div class="tool-row">' +
        '<div><div class="tool-name">' + esc(m.name) + '</div><div class="tool-desc">' + esc(m.desc) + '</div></div>' +
        '<span class="tool-cat ' + catClass[m.cat] + '">' + esc(m.badge) + '</span>' +
        '<button class="tool-open-btn" data-go="' + m.view + '" type="button">Open</button>' +
      '</div>';
    }).join("");
    if (!listHtml) listHtml = '<p class="hint" style="padding:10px">No tools match this filter.</p>';

    main.innerHTML =
      '<div class="bento-wrap">' +
        '<div class="bento-head">' +
          '<div><p class="bento-greeting">Hey ' + esc(name) + ' 👋</p><h2 class="bento-title">Study tools</h2></div>' +
          '<div class="filter-pills">' +
            ["All", "Recently Used", "Exam Prep", "Daily Life", "Coding"].map(function (p) {
              return '<button class="filter-pill' + (p === filter ? " active" : "") + '" data-filter="' + esc(p) + '" type="button">' + esc(p) + '</button>';
            }).join("") +
          '</div>' +
        '</div>' +
        '<div class="featured-grid">' + featuredHtml + '</div>' +
        '<div class="bento-bottom">' +
          '<div class="tool-list-panel">' +
            '<div class="tool-list-head"><h3>All study tools</h3><a data-goall="1">View all 12</a></div>' +
            listHtml +
          '</div>' +
          '<div class="spotlight-card">' +
            '<p class="spotlight-sub">Recommended for your exams</p>' +
            '<span class="spotlight-badge">Exam Prep</span>' +
            '<h3 class="spotlight-headline">Viva Simulator &amp; Weak Topic Map</h3>' +
            '<button class="spotlight-cta" data-go="viva" type="button">Start practice</button>' +
          '</div>' +
        '</div>' +
      '</div>';

    // bind filters
    main.querySelectorAll("[data-filter]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        homeFilter = btn.getAttribute("data-filter");
        paintHome(main);
      });
    });
    // bind go buttons
    main.querySelectorAll("[data-go]").forEach(function (btn) {
      btn.addEventListener("click", function () { go(btn.getAttribute("data-go")); });
    });
    var viewAll = main.querySelector("[data-goall]");
    if (viewAll) viewAll.addEventListener("click", function () { homeFilter = "All"; paintHome(main); });
  }

  registerView("home", { title: "Home", render: function (main) { paintHome(main); } });

  // ----------------------------- Shell + boot -----------------------------
  function initShell() {
    qsa(".nav-item").forEach(function (btn) {
      btn.addEventListener("click", function () { go(btn.getAttribute("data-view")); });
    });
    var menuBtn = document.getElementById("menu-btn");
    var closeBtn = document.getElementById("sidebar-close");
    var overlay = document.getElementById("sidebar-overlay");
    var sidebar = document.getElementById("sidebar");
    if (menuBtn) menuBtn.addEventListener("click", function () {
      if (sidebar) sidebar.classList.add("open");
      if (overlay) overlay.classList.add("open");
    });
    var close = function () {
      if (sidebar) sidebar.classList.remove("open");
      if (overlay) overlay.classList.remove("open");
    };
    if (closeBtn) closeBtn.addEventListener("click", close);
    if (overlay) overlay.addEventListener("click", close);

    var usageBtn = document.getElementById("topbar-usage");
    var showUsageInfo = function () {
      if (state.ai) toast("You have " + state.ai.remaining + " of " + state.ai.limit + " free AI requests left today. They reset at midnight UTC.", "");
      else toast("AI usage will appear here.", "");
    };
    if (usageBtn) usageBtn.addEventListener("click", showUsageInfo);
    var usageCard = document.getElementById("usage-card");
    if (usageCard) usageCard.addEventListener("click", showUsageInfo);

    var quickInput = document.getElementById("quick-ask-input");
    var quickBtn = document.getElementById("quick-ask-btn");
    var runQuick = function () {
      var q = (quickInput && quickInput.value || "").trim();
      if (q) {
        // stash draft into doubts view by navigating; store query
        window.sessionStorage.setItem("bp_quick_ask", q);
        go("doubts");
      } else {
        go("home");
      }
    };
    if (quickBtn) quickBtn.addEventListener("click", runQuick);
    if (quickInput) quickInput.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); runQuick(); } });

    var logout = document.getElementById("logout-btn");
    if (logout) logout.addEventListener("click", function () {
      if (!window.confirm("Sign out on this device? You will need to create a new account to use BunkProof here again.")) return;
      api("/api/auth/logout", { method: "POST" }).then(function () { window.location.href = "/"; }).catch(function (err) { toast(err.message, "error"); });
    });

    var avatar = document.getElementById("user-avatar");
    if (avatar && state.user && state.user.name) avatar.textContent = state.user.name.trim().charAt(0).toUpperCase();
    updateUsage();
  }

  document.addEventListener("DOMContentLoaded", function () {
    initShell();
    refreshSession().catch(function () {});
    window.addEventListener("hashchange", function () {
      var hash = (window.location.hash || "").replace(/^#/, "");
      if (views[hash] && hash !== state.view) go(hash);
    });
    if (state.battleCode) {
      go("battle");
      return;
    }
    var initial = (window.location.hash || "").replace(/^#/, "");
    go(views[initial] ? initial : "home");
  });
})();
