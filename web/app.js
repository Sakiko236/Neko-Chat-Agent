/* Neko Chat Agent Frontend */
(function () {
  "use strict";

  // ------------------------------------------------------------------
  // SVG Icons (icon-first UI)
  // ------------------------------------------------------------------
  const ICONS = {
    copy: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>`,
    check: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>`,
    alert: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>`,
    spinner: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-6.219-8.56"></path></svg>`,
    fileCreate: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="12" y1="18" x2="12" y2="12"></line><line x1="9" y1="15" x2="15" y2="15"></line></svg>`,
    fileChange: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"></path><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path></svg>`,
    fileDelete: `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"></path><path d="M10 11v6"></path><path d="M14 11v6"></path></svg>`,
    paperclip: `<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"></path></svg>`,
    close: `<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>`,
    trash: `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"></path><path d="M10 11v6"></path><path d="M14 11v6"></path></svg>`,
  };

  // ------------------------------------------------------------------
  // Markdown + highlight.js + KaTeX Engine
  // ------------------------------------------------------------------
  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function decodeXmlEntities(str) {
    return String(str)
      .replace(/&quot;/g, '"')
      .replace(/&apos;/g, "'")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&amp;/g, "&");
  }

  function isValidMathDelimiter(state, pos) {
    const prevChar = pos > 0 ? state.src.charCodeAt(pos - 1) : -1;
    const nextChar = pos + 1 <= state.posMax ? state.src.charCodeAt(pos + 1) : -1;
    let canOpen = true;
    let canClose = true;

    if (
      prevChar === 0x20 ||
      prevChar === 0x09 ||
      (nextChar >= 0x30 && nextChar <= 0x39)
    ) {
      canClose = false;
    }
    if (nextChar === 0x20 || nextChar === 0x09) {
      canOpen = false;
    }
    return { canOpen, canClose };
  }

  function mathPlugin(md) {
    // Inline $...$
    md.inline.ruler.after("escape", "math_inline", function (state, silent) {
      if (state.src[state.pos] !== "$") return false;
      // Avoid $$ here (handled by block or inline display)
      if (state.src[state.pos + 1] === "$") return false;

      const res = isValidMathDelimiter(state, state.pos);
      if (!res.canOpen) {
        if (!silent) state.pending += "$";
        state.pos += 1;
        return true;
      }

      const start = state.pos + 1;
      let match = start;
      while ((match = state.src.indexOf("$", match)) !== -1) {
        let pos = match - 1;
        while (state.src[pos] === "\\") pos -= 1;
        if ((match - pos) % 2 === 1) break;
        match += 1;
      }

      if (match === -1) {
        if (!silent) state.pending += "$";
        state.pos = start;
        return true;
      }

      if (match - start === 0) {
        if (!silent) state.pending += "$$";
        state.pos = start + 1;
        return true;
      }

      const closeRes = isValidMathDelimiter(state, match);
      if (!closeRes.canClose) {
        if (!silent) state.pending += "$";
        state.pos = start;
        return true;
      }

      if (!silent) {
        const token = state.push("math_inline", "math", 0);
        token.markup = "$";
        token.content = state.src.slice(start, match);
      }
      state.pos = match + 1;
      return true;
    });

    // Inline $$...$$ fallback (when used mid-paragraph)
    md.inline.ruler.after("math_inline", "math_inline_block", function (state, silent) {
      if (state.src.slice(state.pos, state.pos + 2) !== "$$") return false;
      const start = state.pos + 2;
      const end = state.src.indexOf("$$", start);
      if (end === -1) return false;
      if (!silent) {
        const token = state.push("math_block", "math", 0);
        token.markup = "$$";
        token.content = state.src.slice(start, end).trim();
      }
      state.pos = end + 2;
      return true;
    });

    // Block $$...$$
    md.block.ruler.after("blockquote", "math_block", function (state, start, end, silent) {
      let pos = state.bMarks[start] + state.tShift[start];
      let max = state.eMarks[start];

      if (pos + 2 > max) return false;
      if (state.src.slice(pos, pos + 2) !== "$$") return false;

      pos += 2;
      let firstLine = state.src.slice(pos, max);
      if (silent) return true;

      let found = false;
      if (firstLine.trim().slice(-2) === "$$") {
        firstLine = firstLine.trim().slice(0, -2);
        found = true;
      }

      let next = start;
      let lastLine = "";
      while (!found) {
        next += 1;
        if (next >= end) break;
        pos = state.bMarks[next] + state.tShift[next];
        max = state.eMarks[next];
        if (pos < max && state.tShift[next] < state.blkIndent) break;
        const line = state.src.slice(pos, max);
        if (line.trim().slice(-2) === "$$") {
          const lastPos = state.src.slice(0, max).lastIndexOf("$$");
          lastLine = state.src.slice(pos, lastPos);
          found = true;
        }
      }

      state.line = next + 1;
      const token = state.push("math_block", "math", 0);
      token.block = true;
      token.content =
        (firstLine && firstLine.trim() ? firstLine + "\n" : "") +
        state.getLines(start + 1, next, state.tShift[start], true) +
        (lastLine && lastLine.trim() ? lastLine : "");
      token.map = [start, state.line];
      token.markup = "$$";
      return true;
    });

    md.renderer.rules.math_inline = function (tokens, idx) {
      const latex = tokens[idx].content;
      try {
        return window.katex.renderToString(latex, {
          displayMode: false,
          throwOnError: false,
          strict: false,
        });
      } catch (_) {
        return escapeHtml("$" + latex + "$");
      }
    };

    md.renderer.rules.math_block = function (tokens, idx) {
      const latex = tokens[idx].content;
      try {
        return (
          '<div class="math-block">' +
          window.katex.renderToString(latex, {
            displayMode: true,
            throwOnError: false,
            strict: false,
          }) +
          "</div>"
        );
      } catch (_) {
        return "<pre>" + escapeHtml(latex) + "</pre>";
      }
    };
  }

  function createMarkdownEngine() {
    const md = window.markdownit({
      html: false,
      linkify: true,
      breaks: true,
      typographer: false,
    });

    md.use(mathPlugin);

    // Custom code block renderer with highlight.js and single top-right copy icon
    md.renderer.rules.fence = function (tokens, idx) {
      const token = tokens[idx];
      const lang = (token.info || "").trim().split(/\s+/)[0];
      const code = token.content || "";
      let highlighted = "";

      if (window.hljs) {
        try {
          if (lang && window.hljs.getLanguage(lang)) {
            highlighted = window.hljs.highlight(code, { language: lang, ignoreIllegals: true }).value;
          } else {
            highlighted = window.hljs.highlightAuto(code).value;
          }
        } catch (_) {
          highlighted = escapeHtml(code);
        }
      } else {
        highlighted = escapeHtml(code);
      }

      const encodedRaw = encodeURIComponent(code);
      return (
        `<div class="code-block-wrap">` +
        `<button class="code-copy-btn" type="button" title="复制" data-code="${encodedRaw}">${ICONS.copy}</button>` +
        `<pre><code class="hljs">${highlighted}</code></pre>` +
        `</div>`
      );
    };

    return md;
  }

  const mdEngine = createMarkdownEngine();

  // ------------------------------------------------------------------
  // Silent Thinking Filter & File-Op XML Badge Replacement
  // ------------------------------------------------------------------
  function stripThinking(text) {
    if (!text) return "";
    return text
      .replace(/<think\b[^>]*>[\s\S]*?<\/think>/gi, "")
      .replace(/<think\b[^>]*>[\s\S]*$/gi, "");
  }

  function findFencedRanges(text) {
    const ranges = [];
    const fenceRe = /(^|\n)([ \t]{0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?\n[ \t]{0,3}\3[ \t]*(?=\n|$))/g;
    let m;
    while ((m = fenceRe.exec(text)) !== null) {
      const start = m.index + m[1].length;
      const end = start + m[2].length;
      ranges.push([start, end]);
    }
    return ranges;
  }

  function isInsideRanges(pos, ranges) {
    for (let i = 0; i < ranges.length; i++) {
      if (pos >= ranges[i][0] && pos < ranges[i][1]) return true;
    }
    return false;
  }

  function renderFileOpBadgeHtml(opType, pathStr, statusObj) {
    let typeIcon = ICONS.fileChange;
    let opLabel = "修改文件";
    if (opType === "create") {
      typeIcon = ICONS.fileCreate;
      opLabel = "创建文件";
    } else if (opType === "delete") {
      typeIcon = ICONS.fileDelete;
      opLabel = "删除文件";
    }

    let statusClass = "pending";
    let statusIcon = ICONS.spinner;
    let statusTitle = "执行中...";

    if (statusObj) {
      if (statusObj.ok) {
        statusClass = "ok";
        statusIcon = ICONS.check;
        statusTitle = statusObj.message || "执行成功";
      } else {
        statusClass = "err";
        statusIcon = ICONS.alert;
        statusTitle = statusObj.message || "执行失败";
      }
    }

    const safePath = escapeHtml(pathStr || "...");
    return (
      `<div class="file-op-badge">` +
      `<span class="file-op-type-icon" title="${escapeHtml(opLabel)}">${typeIcon}</span>` +
      `<span class="file-op-path" title="${safePath}">${safePath}</span>` +
      `<span class="file-op-status-icon ${statusClass}" title="${escapeHtml(statusTitle)}">${statusIcon}</span>` +
      `</div>`
    );
  }

  function renderAssistantHtml(visibleContent, fileOps, isStreaming) {
    const cleaned = stripThinking(visibleContent || "");
    const fences = findFencedRanges(cleaned);

    const completeTagRe =
      /(<create_local_file\s+path=(["'])(.*?)\2\s*>[\s\S]*?<\/create_local_file>)|(<change_local_file\s+path=(["'])(.*?)\5\s*>[\s\S]*?<\/change_local_file>)|(<delete_local_file\s+path=(["'])(.*?)\8\s*(?:\/>|>\s*<\/delete_local_file>))/g;

    const placeholders = [];
    let out = "";
    let lastIdx = 0;
    let opCounter = 0;
    let match;

    while ((match = completeTagRe.exec(cleaned)) !== null) {
      if (isInsideRanges(match.index, fences)) {
        continue;
      }
      out += cleaned.slice(lastIdx, match.index);

      let opType = "change";
      let pathStr = "";
      if (match[1]) {
        opType = "create";
        pathStr = decodeXmlEntities(match[3]).trim();
      } else if (match[4]) {
        opType = "change";
        pathStr = decodeXmlEntities(match[6]).trim();
      } else if (match[7]) {
        opType = "delete";
        pathStr = decodeXmlEntities(match[9]).trim();
      }

      const tokenKey = `NEKOFILEOPTOKEN${opCounter}END`;
      const statusObj = Array.isArray(fileOps) ? fileOps[opCounter] : null;
      placeholders.push({
        key: tokenKey,
        html: renderFileOpBadgeHtml(opType, pathStr, statusObj),
      });
      out += `\n\n${tokenKey}\n\n`;
      opCounter += 1;
      lastIdx = completeTagRe.lastIndex;
    }

    let tail = cleaned.slice(lastIdx);

    // Hide any incomplete trailing XML file-op tag while streaming
    if (isStreaming) {
      const partialRe = /<(create_local_file|change_local_file|delete_local_file)\b[\s\S]*$/;
      const pm = partialRe.exec(tail);
      if (pm) {
        const absStart = lastIdx + pm.index;
        if (!isInsideRanges(absStart, fences)) {
          const tagName = pm[1];
          const opType =
            tagName === "create_local_file"
              ? "create"
              : tagName === "delete_local_file"
              ? "delete"
              : "change";
          const pathMatch = /path=(["'])(.*?)\1/.exec(pm[0]);
          const pathStr = pathMatch ? decodeXmlEntities(pathMatch[2]).trim() : "...";
          const pendingKey = `NEKOFILEOPPENDINGTOKENEND`;
          placeholders.push({
            key: pendingKey,
            html: renderFileOpBadgeHtml(opType, pathStr, null),
          });
          tail = tail.slice(0, pm.index) + `\n\n${pendingKey}\n\n`;
        }
      }
    }

    out += tail;

    if (!out.trim()) {
      if (isStreaming) {
        return `<div class="typing-indicator"><span class="typing-dot"></span><span class="typing-dot"></span><span class="typing-dot"></span></div>`;
      }
      return "";
    }

    let html = mdEngine.render(out);
    for (let i = 0; i < placeholders.length; i++) {
      const ph = placeholders[i];
      const wrapped = new RegExp(`<p>\\s*${ph.key}\\s*<\\/p>`, "g");
      html = html.replace(wrapped, ph.html);
      html = html.replaceAll(ph.key, ph.html);
    }
    return html;
  }

  // ------------------------------------------------------------------
  // Application State
  // ------------------------------------------------------------------
  const state = {
    config: { active_profile_id: "", profiles: [] },
    sessions: [],
    currentSessionId: null,
    messages: [],
    pendingAttachments: [], // [{ path, name }]
    isStreaming: false,
    streamingMsgId: null,
    drawerOpen: false,
    settingsOpen: false,
    editingProfileId: "",
    saveTimer: null,
    toastTimer: null,
    dragCounter: 0,
  };

  // DOM References
  const el = {
    app: document.getElementById("app"),
    btnDrawer: document.getElementById("btn-drawer"),
    profileQuickSelect: document.getElementById("profile-quick-select"),
    btnNewChat: document.getElementById("btn-new-chat"),
    btnSettings: document.getElementById("btn-settings"),

    chatViewport: document.getElementById("chat-viewport"),
    messagesContainer: document.getElementById("messages-container"),

    attachmentChips: document.getElementById("attachment-chips"),
    btnAttach: document.getElementById("btn-attach"),
    chatInput: document.getElementById("chat-input"),
    btnSend: document.getElementById("btn-send"),
    iconSend: document.getElementById("icon-send"),
    iconStop: document.getElementById("icon-stop"),

    drawerBackdrop: document.getElementById("drawer-backdrop"),
    historyDrawer: document.getElementById("history-drawer"),
    sessionList: document.getElementById("session-list"),

    settingsView: document.getElementById("settings-view"),
    btnSettingsBack: document.getElementById("btn-settings-back"),
    settingsProfileSelect: document.getElementById("settings-profile-select"),
    btnAddProfile: document.getElementById("btn-add-profile"),
    btnDeleteProfile: document.getElementById("btn-delete-profile"),
    fieldName: document.getElementById("field-name"),
    fieldApiBase: document.getElementById("field-api-base"),
    fieldApiKey: document.getElementById("field-api-key"),
    fieldModel: document.getElementById("field-model"),
    fieldReasoning: document.getElementById("field-reasoning"),
    btnToggleKey: document.getElementById("btn-toggle-key"),
    iconEye: document.getElementById("icon-eye"),
    iconEyeOff: document.getElementById("icon-eye-off"),

    dropOverlay: document.getElementById("drop-overlay"),
    toast: document.getElementById("toast"),
  };

  // ------------------------------------------------------------------
  // Helpers
  // ------------------------------------------------------------------
  function api() {
    return window.pywebview && window.pywebview.api;
  }

  function showToast(message) {
    if (!message) return;
    el.toast.textContent = message;
    el.toast.classList.remove("hidden");
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => {
      el.toast.classList.add("hidden");
    }, 3200);
  }

  function isNearBottom() {
    const vp = el.chatViewport;
    return vp.scrollHeight - vp.scrollTop - vp.clientHeight < 90;
  }

  function scrollToBottom(force) {
    if (force || isNearBottom()) {
      el.chatViewport.scrollTop = el.chatViewport.scrollHeight;
    }
  }

  function autoResizeInput() {
    el.chatInput.style.height = "auto";
    el.chatInput.style.height = Math.min(el.chatInput.scrollHeight, 180) + "px";
  }

  function setStreamingUi(streaming) {
    state.isStreaming = streaming;
    if (streaming) {
      el.btnSend.classList.add("streaming");
      el.btnSend.title = "停止生成";
      el.btnSend.setAttribute("aria-label", "停止生成");
      el.iconSend.classList.add("hidden");
      el.iconStop.classList.remove("hidden");
    } else {
      el.btnSend.classList.remove("streaming");
      el.btnSend.title = "发送";
      el.btnSend.setAttribute("aria-label", "发送");
      el.iconSend.classList.remove("hidden");
      el.iconStop.classList.add("hidden");
    }
  }

  // ------------------------------------------------------------------
  // Rendering: Top Profile Switcher & Settings Page
  // ------------------------------------------------------------------
  function renderProfileSelectors() {
    const profiles = state.config.profiles || [];
    const activeId = state.config.active_profile_id || "";

    // Top bar quick switcher
    el.profileQuickSelect.innerHTML = "";
    if (profiles.length === 0) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "未配置";
      el.profileQuickSelect.appendChild(opt);
      el.profileQuickSelect.disabled = true;
    } else {
      el.profileQuickSelect.disabled = false;
      profiles.forEach((p) => {
        const opt = document.createElement("option");
        opt.value = p.id;
        opt.textContent = (p.name || "未命名配置").trim();
        if (p.id === activeId) opt.selected = true;
        el.profileQuickSelect.appendChild(opt);
      });
    }

    // Settings profile selector
    el.settingsProfileSelect.innerHTML = "";
    if (profiles.length === 0) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "暂无配置";
      el.settingsProfileSelect.appendChild(opt);
      el.settingsProfileSelect.disabled = true;
      el.btnDeleteProfile.disabled = true;
      state.editingProfileId = "";
      populateSettingsForm(null);
      return;
    }

    el.settingsProfileSelect.disabled = false;
    el.btnDeleteProfile.disabled = false;

    const validEdit = profiles.some((p) => p.id === state.editingProfileId);
    if (!validEdit) {
      state.editingProfileId = activeId || profiles[0].id;
    }

    profiles.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = (p.name || "未命名配置").trim();
      if (p.id === state.editingProfileId) opt.selected = true;
      el.settingsProfileSelect.appendChild(opt);
    });

    const current = profiles.find((p) => p.id === state.editingProfileId) || profiles[0];
    populateSettingsForm(current);
  }

  function populateSettingsForm(profile) {
    const disabled = !profile;
    el.fieldName.disabled = disabled;
    el.fieldApiBase.disabled = disabled;
    el.fieldApiKey.disabled = disabled;
    el.fieldModel.disabled = disabled;
    el.fieldReasoning.disabled = disabled;
    el.btnToggleKey.disabled = disabled;

    if (!profile) {
      el.fieldName.value = "";
      el.fieldApiBase.value = "";
      el.fieldApiKey.value = "";
      el.fieldModel.value = "";
      el.fieldReasoning.value = "";
      return;
    }

    el.fieldName.value = profile.name || "";
    el.fieldApiBase.value = profile.api_base || "";
    el.fieldApiKey.value = profile.api_key || "";
    el.fieldModel.value = profile.model || "";
    el.fieldReasoning.value = profile.reasoning_effort || "";
  }

  async function flushSettingsSave() {
    clearTimeout(state.saveTimer);
    if (!state.editingProfileId || !api()) return;
    const payload = {
      id: state.editingProfileId,
      name: el.fieldName.value.trim(),
      api_base: el.fieldApiBase.value.trim(),
      api_key: el.fieldApiKey.value,
      model: el.fieldModel.value.trim(),
      reasoning_effort: el.fieldReasoning.value.trim(),
    };
    const updatedCfg = await api().upsert_profile(payload);
    state.config = updatedCfg;
    // Update labels in dropdowns without resetting input cursor
    Array.from(el.profileQuickSelect.options).forEach((opt) => {
      if (opt.value === payload.id) opt.textContent = payload.name || "未命名配置";
    });
    Array.from(el.settingsProfileSelect.options).forEach((opt) => {
      if (opt.value === payload.id) opt.textContent = payload.name || "未命名配置";
    });
  }

  function scheduleSettingsSave() {
    clearTimeout(state.saveTimer);
    state.saveTimer = setTimeout(() => {
      flushSettingsSave();
    }, 250);
  }

  // ------------------------------------------------------------------
  // Rendering: History Drawer
  // ------------------------------------------------------------------
  function renderSessionsList() {
    el.sessionList.innerHTML = "";
    (state.sessions || []).forEach((s) => {
      const item = document.createElement("div");
      item.className = "session-item" + (s.session_id === state.currentSessionId ? " active" : "");

      const title = document.createElement("span");
      title.className = "session-title";
      title.textContent = s.title || "新对话";
      title.title = s.title || "新对话";

      const delBtn = document.createElement("button");
      delBtn.className = "session-delete-btn";
      delBtn.type = "button";
      delBtn.title = "删除会话";
      delBtn.setAttribute("aria-label", "删除会话");
      delBtn.innerHTML = ICONS.trash;

      delBtn.addEventListener("click", async (evt) => {
        evt.stopPropagation();
        if (!api()) return;
        const remaining = await api().delete_session(s.session_id);
        state.sessions = remaining || [];
        if (state.currentSessionId === s.session_id) {
          startNewChat();
        } else {
          renderSessionsList();
        }
      });

      item.addEventListener("click", async () => {
        if (state.isStreaming) {
          showToast("请先停止当前生成");
          return;
        }
        await openSession(s.session_id);
        setDrawerOpen(false);
      });

      item.appendChild(title);
      item.appendChild(delBtn);
      el.sessionList.appendChild(item);
    });
  }

  function setDrawerOpen(open) {
    state.drawerOpen = open;
    el.historyDrawer.classList.toggle("open", open);
    el.historyDrawer.setAttribute("aria-hidden", String(!open));
    el.drawerBackdrop.classList.toggle("hidden", !open);
  }

  async function setSettingsOpen(open) {
    if (!open && state.settingsOpen) {
      await flushSettingsSave();
      renderProfileSelectors();
    }
    state.settingsOpen = open;
    if (open) {
      setDrawerOpen(false);
      state.editingProfileId = state.config.active_profile_id || "";
      renderProfileSelectors();
    }
    el.settingsView.classList.toggle("hidden", !open);
    el.settingsView.setAttribute("aria-hidden", String(!open));
  }

  // ------------------------------------------------------------------
  // Rendering: Attachment Chips
  // ------------------------------------------------------------------
  function renderAttachmentChips() {
    el.attachmentChips.innerHTML = "";
    if (!state.pendingAttachments.length) {
      el.attachmentChips.classList.add("hidden");
      return;
    }
    el.attachmentChips.classList.remove("hidden");

    state.pendingAttachments.forEach((file, idx) => {
      const chip = document.createElement("div");
      chip.className = "attach-chip";
      chip.title = file.path;

      const nameSpan = document.createElement("span");
      nameSpan.className = "attach-chip-name";
      nameSpan.textContent = file.name;

      const rmBtn = document.createElement("button");
      rmBtn.className = "attach-chip-remove";
      rmBtn.type = "button";
      rmBtn.title = "移除";
      rmBtn.setAttribute("aria-label", "移除");
      rmBtn.innerHTML = ICONS.close;
      rmBtn.addEventListener("click", () => {
        state.pendingAttachments.splice(idx, 1);
        renderAttachmentChips();
      });

      chip.appendChild(nameSpan);
      chip.appendChild(rmBtn);
      el.attachmentChips.appendChild(chip);
    });
  }

  function addPendingAttachments(files) {
    if (!Array.isArray(files) || !files.length) return;
    const existing = new Set(state.pendingAttachments.map((f) => f.path));
    files.forEach((f) => {
      if (f && f.path && !existing.has(f.path)) {
        state.pendingAttachments.push({ path: f.path, name: f.name || f.path });
        existing.add(f.path);
      }
    });
    renderAttachmentChips();
  }

  // ------------------------------------------------------------------
  // Rendering: Messages
  // ------------------------------------------------------------------
  function buildMessageNode(msg) {
    const row = document.createElement("div");
    row.className = `msg-row ${msg.role}`;
    row.dataset.msgId = msg.id || "";

    if (msg.role === "user") {
      if (Array.isArray(msg.attachments) && msg.attachments.length > 0) {
        const attachWrap = document.createElement("div");
        attachWrap.className = "user-attachments";
        msg.attachments.forEach((fname) => {
          const chip = document.createElement("div");
          chip.className = "history-attach-chip";
          chip.innerHTML = `${ICONS.paperclip}<span>${escapeHtml(fname)}</span>`;
          attachWrap.appendChild(chip);
        });
        row.appendChild(attachWrap);
      }

      if (msg.content) {
        const bubble = document.createElement("div");
        bubble.className = "user-bubble";
        bubble.textContent = msg.content;
        row.appendChild(bubble);
      }
      return row;
    }

    // Assistant message
    const body = document.createElement("div");
    body.className = "assistant-body markdown-body";
    const streamingThis = state.isStreaming && state.streamingMsgId === msg.id;
    body.innerHTML = renderAssistantHtml(msg.content, msg.file_ops, streamingThis);
    row.appendChild(body);

    if (msg.error) {
      const errDiv = document.createElement("div");
      errDiv.className = "assistant-error";
      errDiv.textContent = msg.error;
      row.appendChild(errDiv);
    }
    return row;
  }

  function renderAllMessages() {
    el.messagesContainer.innerHTML = "";
    state.messages.forEach((msg) => {
      el.messagesContainer.appendChild(buildMessageNode(msg));
    });
    scrollToBottom(true);
  }

  function updateAssistantNode(msgId) {
    const msg = state.messages.find((m) => m.id === msgId);
    if (!msg) return;
    const row = el.messagesContainer.querySelector(`.msg-row[data-msg-id="${CSS.escape(msgId)}"]`);
    if (!row) return;

    const shouldStick = isNearBottom();
    const body = row.querySelector(".assistant-body");
    const streamingThis = state.isStreaming && state.streamingMsgId === msgId;
    if (body) {
      body.innerHTML = renderAssistantHtml(msg.content, msg.file_ops, streamingThis);
    }

    let errDiv = row.querySelector(".assistant-error");
    if (msg.error) {
      if (!errDiv) {
        errDiv = document.createElement("div");
        errDiv.className = "assistant-error";
        row.appendChild(errDiv);
      }
      errDiv.textContent = msg.error;
    } else if (errDiv) {
      errDiv.remove();
    }

    if (shouldStick) {
      scrollToBottom(true);
    }
  }

  // ------------------------------------------------------------------
  // Actions
  // ------------------------------------------------------------------
  function startNewChat() {
    if (state.isStreaming && api()) {
      api().stop_generation();
    }
    setStreamingUi(false);
    state.streamingMsgId = null;
    state.currentSessionId = null;
    state.messages = [];
    state.pendingAttachments = [];
    renderAttachmentChips();
    renderAllMessages();
    renderSessionsList();
    el.chatInput.focus();
  }

  async function openSession(sessionId) {
    if (!api()) return;
    const data = await api().load_session(sessionId);
    if (!data) return;
    state.currentSessionId = data.session_id;
    state.messages = data.messages || [];
    state.pendingAttachments = [];
    renderAttachmentChips();
    renderAllMessages();
    renderSessionsList();
  }

  async function handleSendOrStop() {
    if (!api()) return;

    if (state.isStreaming) {
      await api().stop_generation();
      return;
    }

    const text = el.chatInput.value.trim();
    const attachPaths = state.pendingAttachments.map((f) => f.path);
    if (!text && attachPaths.length === 0) return;

    // Immediately clear input & attachment chips per PRD single-turn spec
    el.chatInput.value = "";
    autoResizeInput();
    state.pendingAttachments = [];
    renderAttachmentChips();

    const res = await api().send_message(state.currentSessionId, text, attachPaths);
    if (!res || !res.ok) {
      showToast((res && res.error) || "发送失败");
      return;
    }

    if (Array.isArray(res.warnings) && res.warnings.length > 0) {
      showToast(res.warnings[0]);
    }

    state.currentSessionId = res.session_id;
    state.sessions = res.sessions || state.sessions;
    renderSessionsList();

    const userMsg = res.user_message;
    const assistantMsg = {
      id: res.assistant_message_id,
      role: "assistant",
      content: "",
      file_ops: [],
    };

    state.messages.push(userMsg, assistantMsg);
    state.streamingMsgId = assistantMsg.id;
    setStreamingUi(true);

    el.messagesContainer.appendChild(buildMessageNode(userMsg));
    el.messagesContainer.appendChild(buildMessageNode(assistantMsg));
    scrollToBottom(true);
  }

  // ------------------------------------------------------------------
  // Backend Event Dispatcher (called by Python via evaluate_js)
  // ------------------------------------------------------------------
  window.__nekoDispatch = function (eventName, payload) {
    if (eventName === "window_maximized") {
      updateMaximizedUi(Boolean(payload && payload.maximized));
      return;
    }

    if (eventName === "files_dropped") {
      state.dragCounter = 0;
      el.dropOverlay.classList.add("hidden");
      if (!state.settingsOpen) {
        addPendingAttachments(payload.files || []);
      }
      return;
    }

    if (eventName === "drag_ended") {
      state.dragCounter = 0;
      el.dropOverlay.classList.add("hidden");
      return;
    }

    if (eventName === "stream_update") {
      if (payload.session_id !== state.currentSessionId) return;
      const msg = state.messages.find((m) => m.id === payload.message_id);
      if (!msg) return;
      msg.content = payload.visible_content || "";
      msg.file_ops = payload.file_ops || [];
      updateAssistantNode(msg.id);
      return;
    }

    if (eventName === "stream_done") {
      if (Array.isArray(payload.sessions)) {
        state.sessions = payload.sessions;
        renderSessionsList();
      }
      setStreamingUi(false);
      state.streamingMsgId = null;
      if (payload.session_id === state.currentSessionId) {
        const msg = state.messages.find((m) => m.id === payload.message_id);
        if (msg) {
          msg.content = payload.visible_content || "";
          msg.file_ops = payload.file_ops || [];
          updateAssistantNode(msg.id);
        }
      }
      return;
    }

    if (eventName === "stream_error") {
      if (Array.isArray(payload.sessions)) {
        state.sessions = payload.sessions;
        renderSessionsList();
      }
      setStreamingUi(false);
      state.streamingMsgId = null;
      if (payload.session_id === state.currentSessionId) {
        const msg = state.messages.find((m) => m.id === payload.message_id);
        if (msg) {
          msg.content = payload.visible_content || "";
          msg.file_ops = payload.file_ops || [];
          msg.error = payload.error || "请求失败";
          updateAssistantNode(msg.id);
        }
      }
      showToast(payload.error || "请求失败");
    }
  };

  // ------------------------------------------------------------------
  // Custom Frameless Window Controls, Drag & 8-Edge Resize
  // ------------------------------------------------------------------
  function updateMaximizedUi(isMaximized) {
    el.app.classList.toggle("maximized", Boolean(isMaximized));
    document.querySelectorAll('[data-win-action="maximize"]').forEach((btn) => {
      btn.title = isMaximized ? "还原" : "最大化";
      btn.setAttribute("aria-label", isMaximized ? "还原" : "最大化");
      const maxIcon = btn.querySelector(".icon-win-max");
      const restoreIcon = btn.querySelector(".icon-win-restore");
      if (maxIcon) maxIcon.classList.toggle("hidden", Boolean(isMaximized));
      if (restoreIcon) restoreIcon.classList.toggle("hidden", !isMaximized);
    });
  }

  document.querySelectorAll("[data-win-action]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!api()) return;
      const action = btn.dataset.winAction;
      if (action === "minimize") {
        await api().window_minimize();
      } else if (action === "maximize") {
        const res = await api().window_toggle_maximize();
        if (res && typeof res.maximized === "boolean") {
          updateMaximizedUi(res.maximized);
        }
      } else if (action === "close") {
        await flushSettingsSave();
        await api().window_close();
      }
    });
  });

  document.querySelectorAll("[data-drag-bar='true']").forEach((bar) => {
    bar.addEventListener("mousedown", (evt) => {
      if (evt.button !== 0 || !api()) return;
      // Ignore clicks on interactive controls inside header
      if (evt.target.closest("button, select, input, a")) return;
      evt.preventDefault();
      if (evt.detail === 2) {
        api()
          .window_toggle_maximize()
          .then((res) => {
            if (res && typeof res.maximized === "boolean") {
              updateMaximizedUi(res.maximized);
            }
          });
        return;
      }
      api().window_start_drag();
    });
  });

  document.querySelectorAll(".resize-handle").forEach((handle) => {
    handle.addEventListener("mousedown", (evt) => {
      if (evt.button !== 0 || !api()) return;
      evt.preventDefault();
      api().window_start_resize(handle.dataset.edge);
    });
  });

  // ------------------------------------------------------------------
  // Event Listeners
  // ------------------------------------------------------------------
  el.btnDrawer.addEventListener("click", () => {
    setDrawerOpen(!state.drawerOpen);
  });

  el.drawerBackdrop.addEventListener("click", () => {
    setDrawerOpen(false);
  });

  el.profileQuickSelect.addEventListener("change", async () => {
    if (!api()) return;
    const pid = el.profileQuickSelect.value;
    state.config = await api().set_active_profile(pid);
    renderProfileSelectors();
  });

  el.btnNewChat.addEventListener("click", () => {
    startNewChat();
  });

  el.btnSettings.addEventListener("click", () => {
    setSettingsOpen(true);
  });

  el.btnSettingsBack.addEventListener("click", () => {
    setSettingsOpen(false);
  });

  el.settingsProfileSelect.addEventListener("change", async () => {
    await flushSettingsSave();
    const pid = el.settingsProfileSelect.value;
    state.editingProfileId = pid;
    if (api() && pid) {
      state.config = await api().set_active_profile(pid);
    }
    renderProfileSelectors();
  });

  el.btnAddProfile.addEventListener("click", async () => {
    if (!api()) return;
    await flushSettingsSave();
    const res = await api().create_profile("New Profile");
    state.config = res.config;
    state.editingProfileId = res.created.id;
    renderProfileSelectors();
    el.fieldName.focus();
    el.fieldName.select();
  });

  el.btnDeleteProfile.addEventListener("click", async () => {
    if (!api() || !state.editingProfileId) return;
    clearTimeout(state.saveTimer);
    state.config = await api().delete_profile(state.editingProfileId);
    state.editingProfileId = state.config.active_profile_id || "";
    renderProfileSelectors();
  });

  [el.fieldName, el.fieldApiBase, el.fieldApiKey, el.fieldModel, el.fieldReasoning].forEach(
    (input) => {
      input.addEventListener("input", scheduleSettingsSave);
      input.addEventListener("blur", flushSettingsSave);
    }
  );

  el.btnToggleKey.addEventListener("click", () => {
    const isPassword = el.fieldApiKey.type === "password";
    el.fieldApiKey.type = isPassword ? "text" : "password";
    el.iconEye.classList.toggle("hidden", isPassword);
    el.iconEyeOff.classList.toggle("hidden", !isPassword);
  });

  el.btnAttach.addEventListener("click", async () => {
    if (!api()) return;
    const files = await api().pick_files();
    addPendingAttachments(files);
  });

  el.btnSend.addEventListener("click", handleSendOrStop);

  el.chatInput.addEventListener("input", autoResizeInput);

  el.chatInput.addEventListener("keydown", (evt) => {
    if (evt.key === "Enter" && !evt.shiftKey && !evt.isComposing) {
      evt.preventDefault();
      handleSendOrStop();
    }
  });

  // Delegated click handler for code block copy icon
  el.messagesContainer.addEventListener("click", async (evt) => {
    const btn = evt.target.closest(".code-copy-btn");
    if (!btn) return;
    const raw = decodeURIComponent(btn.dataset.code || "");
    try {
      await navigator.clipboard.writeText(raw);
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = raw;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
    }
    btn.classList.add("copied");
    btn.innerHTML = ICONS.check;
    setTimeout(() => {
      btn.classList.remove("copied");
      btn.innerHTML = ICONS.copy;
    }, 1400);
  });

  // Visual drag-and-drop indicator (pywebview DOMEventHandler handles actual full-path drop)
  document.addEventListener("dragenter", (evt) => {
    if (state.settingsOpen) return;
    if (evt.dataTransfer && evt.dataTransfer.types && Array.from(evt.dataTransfer.types).includes("Files")) {
      state.dragCounter += 1;
      el.dropOverlay.classList.remove("hidden");
    }
  });

  document.addEventListener("dragleave", () => {
    state.dragCounter = Math.max(0, state.dragCounter - 1);
    if (state.dragCounter === 0) {
      el.dropOverlay.classList.add("hidden");
    }
  });

  document.addEventListener("drop", () => {
    state.dragCounter = 0;
    el.dropOverlay.classList.add("hidden");
  });

  document.addEventListener("keydown", (evt) => {
    if (evt.key === "Escape") {
      if (state.settingsOpen) {
        setSettingsOpen(false);
      } else if (state.drawerOpen) {
        setDrawerOpen(false);
      }
    }
  });

  // ------------------------------------------------------------------
  // Bootstrap on pywebviewready
  // ------------------------------------------------------------------
  async function initApp() {
    if (!api()) return;
    try {
      const init = await api().get_initial_state();
      state.config = init.config || { active_profile_id: "", profiles: [] };
      state.sessions = init.sessions || [];
      renderProfileSelectors();
      renderSessionsList();
      el.chatInput.focus();
    } catch (err) {
      showToast("初始化失败: " + err);
    }
  }

  if (window.pywebview && window.pywebview.api) {
    initApp();
  } else {
    window.addEventListener("pywebviewready", initApp);
  }
})();
