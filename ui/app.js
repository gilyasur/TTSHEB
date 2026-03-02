(function () {
  "use strict";

  const chapterSelect = document.getElementById("chapterSelect");
  const btnPlayPause = document.getElementById("btnPlayPause");
  const btnFloatPlayPause = document.getElementById("btnFloatPlayPause");
  const btnRestart = document.getElementById("btnRestart");
  const lyricsEl = document.getElementById("lyrics");
  const noChapter = document.getElementById("noChapter");
  const audio = document.getElementById("audio");
  const modal = document.getElementById("modal");
  const modalWord = document.getElementById("modalWord");
  const modalChars = document.getElementById("modalChars");
  const modalCharInput = document.getElementById("modalCharInput");
  const modalNiqqud = document.getElementById("modalNiqqud");
  const modalReplacement = document.getElementById("modalReplacement");

  /** סימני ניקוד נפוצים – תו + שם להצגה ב־title */
  const NIQQUD = [
    { char: "\u05B0", name: "שווא" },
    { char: "\u05B1", name: "חטף סגול" },
    { char: "\u05B2", name: "חטף פתח" },
    { char: "\u05B3", name: "חטף קמץ" },
    { char: "\u05B4", name: "חיריק" },
    { char: "\u05B5", name: "צֵרי" },
    { char: "\u05B6", name: "סגול" },
    { char: "\u05B8", name: "קמץ" },
    { char: "\u05B9", name: "חולם" },
    { char: "\u05BB", name: "קובוץ" },
    { char: "\u05BC", name: "דגש" },
    { char: "\u05BF", name: "רפה" },
  ];
  const modalSave = document.getElementById("modalSave");
  const modalRemove = document.getElementById("modalRemove");
  const modalCancel = document.getElementById("modalCancel");
  const modalPaste = document.getElementById("modalPaste");
  const modalAutoNiqqud = document.getElementById("modalAutoNiqqud");
  const modalRemoveNiqqud = document.getElementById("modalRemoveNiqqud");
  const mapPanel = document.getElementById("mapPanel");
  const mapList = document.getElementById("mapList");
  const btnShowMap = document.getElementById("btnShowMap");
  const btnNiqqudSelection = document.getElementById("btnNiqqudSelection");

  let chapters = [];
  let words = [];
  let wordTimings = [];
  let pronunciationMap = {};
  let pronunciationMapPath = "";
  let currentWordIndex = -1;
  let currentWordEl = null;
  let timingScale = 1;
  let highlightRafId = null;
  const syncOffsetInput = document.getElementById("syncOffset");
  const SYNC_OFFSET_KEY = "ttsheb_sync_offset";
  const seekBarWrap = document.getElementById("seekBarWrap");
  const seekBar = document.getElementById("seekBar");
  const timeCurrent = document.getElementById("timeCurrent");
  const timeTotal = document.getElementById("timeTotal");
  const btnSeekBack = document.getElementById("btnSeekBack");
  const btnSeekFwd = document.getElementById("btnSeekFwd");
  let isSeeking = false;

  function getSelectionInLyrics() {
    const sel = window.getSelection();
    if (!sel || sel.rangeCount === 0) return null;
    const range = sel.getRangeAt(0);
    if (!lyricsEl.contains(range.commonAncestorContainer)) return null;
    const text = range.toString().trim();
    return text ? { range, text } : null;
  }

  function updateNiqqudSelectionButton() {
    if (!btnNiqqudSelection) return;
    const sel = getSelectionInLyrics();
    btnNiqqudSelection.disabled = !sel;
  }

  function getSyncOffset() {
    const v = syncOffsetInput?.valueAsNumber;
    return (syncOffsetInput && !isNaN(v)) ? v : 0;
  }

  function formatTime(seconds) {
    if (!isFinite(seconds) || seconds < 0) return "0:00";
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return m + ":" + (s < 10 ? "0" : "") + s;
  }

  function seekBy(seconds) {
    const d = audio.duration;
    if (!isFinite(d) || d <= 0) return;
    audio.currentTime = Math.max(0, Math.min(d, audio.currentTime + seconds));
    updateSeekBar();
    updateHighlight();
  }

  function updateSeekBar() {
    if (!seekBar || !timeCurrent || isSeeking) return;
    const d = audio.duration;
    if (!isFinite(d) || d <= 0) return;
    const t = audio.currentTime;
    seekBar.value = String((t / d) * 100);
    timeCurrent.textContent = formatTime(t);
  }

  function jumpToWordAndPlay(wordIndex) {
    if (wordIndex < 0 || wordIndex >= words.length) return;
    let t = 0;
    if (Array.isArray(wordTimings) && wordTimings.length > 0 && wordIndex < wordTimings.length) {
      t = wordTimings[wordIndex].time * (timingScale || 1);
    } else if (audio.duration && isFinite(audio.duration)) {
      t = (wordIndex / words.length) * audio.duration;
    }
    audio.currentTime = Math.max(0, t);
    currentWordIndex = -1;
    updateHighlight();
    audio.play().catch(() => { });
  }

  function tokenizeHebrewText(text) {
    const tokens = [];
    const regex = /[\u0590-\u05FF\u200f\u202b]+|[^\s\u0590-\u05FF\u200f\u202b]+|\s+/g;
    let m;
    while ((m = regex.exec(text)) !== null) {
      tokens.push({ text: m[0], isSpace: /^\s+$/.test(m[0]) });
    }
    return tokens;
  }

  function renderLyrics(text, timings) {
    lyricsEl.innerHTML = "";
    const fragment = document.createDocumentFragment();
    if (Array.isArray(timings) && timings.length > 0) {
      words = timings.map((t) => t.word);
      lyricsEl.dataset.wordCount = String(words.length);
      timings.forEach((t, i) => {
        const span = document.createElement("span");
        span.className = "word";
        span.textContent = pronunciationMap[t.word] || t.word;
        span.dataset.wordIndex = String(i);
        span.title = "לחיצה כפולה = השמע מכאן | לחיצה = עריכת/הסרת הגייה";
        if (pronunciationMap[t.word]) span.classList.add("has-fix");
        let clickTimer;
        span.addEventListener("click", () => {
          if (clickTimer) return;
          clickTimer = setTimeout(() => {
            clickTimer = null;
            if (window.getSelection().toString().trim()) return;
            openModal(t.word, span);
          }, 250);
        });
        span.addEventListener("dblclick", (e) => {
          e.preventDefault();
          if (clickTimer) clearTimeout(clickTimer);
          clickTimer = null;
          jumpToWordAndPlay(i);
        });
        fragment.appendChild(span);
        if (i < timings.length - 1) fragment.appendChild(document.createTextNode(" "));
      });
    } else {
      const tokens = tokenizeHebrewText(text);
      words = tokens.filter((t) => !t.isSpace);
      lyricsEl.dataset.wordCount = String(words.length);
      let wordIndex = 0;
      tokens.forEach((t) => {
        if (t.isSpace) {
          fragment.appendChild(document.createTextNode(t.text));
        } else {
          const span = document.createElement("span");
          span.className = "word";
          span.textContent = pronunciationMap[t.text] || t.text;
          span.dataset.wordIndex = String(wordIndex);
          span.title = "לחיצה כפולה = השמע מכאן | לחיצה = עריכת/הסרת הגייה";
          if (pronunciationMap[t.text]) span.classList.add("has-fix");
          let clickTimer;
          span.addEventListener("click", () => {
            if (clickTimer) return;
            clickTimer = setTimeout(() => {
              clickTimer = null;
              if (window.getSelection().toString().trim()) return;
              openModal(t.text, span);
            }, 250);
          });
          span.addEventListener("dblclick", (e) => {
            e.preventDefault();
            if (clickTimer) clearTimeout(clickTimer);
            clickTimer = null;
            jumpToWordAndPlay(wordIndex);
          });
          fragment.appendChild(span);
          wordIndex++;
        }
      });
    }
    lyricsEl.appendChild(fragment);
    updateNiqqudSelectionButton();
  }

  function isNiqqudChar(c) {
    return /[\u05B0-\u05BD\u05BF]/.test(c);
  }

  /** מחזיר את הגרפמה (אות + ניקוד) שמכילה את האינדקס, והאות הבסיסית */
  function getGraphemeAt(str, idx) {
    const chars = Array.from(str);
    if (idx < 0 || idx >= chars.length) return null;
    let start = idx;
    while (start > 0 && isNiqqudChar(chars[start - 1])) start--;
    let end = idx;
    while (end < chars.length - 1 && isNiqqudChar(chars[end + 1])) end++;
    const grapheme = chars.slice(start, end + 1).join("");
    const base = (chars.slice(start, end + 1).find((c) => !isNiqqudChar(c)) || chars[start] || "").toString();
    return { start, end: end + 1, grapheme, base };
  }

  function applyNiqqudToSelectedChar(niqqudChar) {
    const idxStr = modal.dataset.charIndex;
    if (idxStr === undefined || idxStr === "") return;
    const idx = Number(idxStr);
    const str =
      modalReplacement.value ||
      modal.dataset.replacement ||
      modal.dataset.word ||
      "";
    const g = getGraphemeAt(str, idx);
    if (!g || !g.base) return;
    const newGrapheme = g.base + niqqudChar;
    const before = str.slice(0, g.start);
    const after = str.slice(g.end);
    const next = before + newGrapheme + after;
    modalReplacement.value = next;
    modal.dataset.replacement = next;
    modalCharInput.value = newGrapheme;
    modal.dataset.charIndex = String(g.start);
    renderModalChars();
  }

  function removeNiqqudFromSelectedChar() {
    const idxStr = modal.dataset.charIndex;
    if (idxStr === undefined || idxStr === "") return;
    const idx = Number(idxStr);
    const str =
      modalReplacement.value ||
      modal.dataset.replacement ||
      modal.dataset.word ||
      "";
    const g = getGraphemeAt(str, idx);
    if (!g || !g.base) return;
    const before = str.slice(0, g.start);
    const after = str.slice(g.end);
    const next = before + g.base + after;
    modalReplacement.value = next;
    modal.dataset.replacement = next;
    modalCharInput.value = g.base;
    modal.dataset.charIndex = String(g.start);
    renderModalChars();
  }

  function renderModalChars() {
    if (!modalChars) return;
    const base =
      modalReplacement.value ||
      modal.dataset.replacement ||
      modal.dataset.word ||
      "";
    modalChars.innerHTML = "";
    const chars = Array.from(base);
    chars.forEach((ch, idx) => {
      const span = document.createElement("button");
      span.type = "button";
      span.className = "char";
      span.textContent = ch === " " ? "␣" : ch;
      span.dataset.charIndex = String(idx);
      if (String(idx) === modal.dataset.charIndex) {
        span.classList.add("selected");
      }
      span.addEventListener("click", () => {
        modal.dataset.charIndex = String(idx);
        const g = getGraphemeAt(base, idx);
        modalCharInput.value = g ? g.grapheme : ch;
        renderModalChars();
        modalCharInput.focus();
      });
      modalChars.appendChild(span);
    });
  }

  function buildNiqqudPalette() {
    if (!modalNiqqud) return;
    modalNiqqud.innerHTML = "";
    NIQQUD.forEach(({ char, name }) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "niqqud-btn";
      btn.textContent = char;
      btn.title = name;
      btn.dataset.niqqud = char;
      btn.addEventListener("click", () => applyNiqqudToSelectedChar(char));
      modalNiqqud.appendChild(btn);
    });
  }

  function findIndexByTime(t) {
    if (!Array.isArray(wordTimings) || wordTimings.length === 0) return -1;
    let lo = 0;
    let hi = wordTimings.length - 1;
    let ans = 0;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (wordTimings[mid].time <= t) {
        ans = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    return ans;
  }

  function updateHighlight() {
    if (currentWordEl) {
      currentWordEl.classList.remove("current");
      currentWordEl = null;
    }
    const tReal = audio.currentTime;
    if (words.length === 0) return;
    const offset = getSyncOffset();
    const tSync = Math.max(0, (tReal - offset) / (timingScale || 1));

    let index = -1;
    if (Array.isArray(wordTimings) && wordTimings.length > 0) {
      index = findIndexByTime(tSync);
      if (index < 0 || index >= words.length) {
        index = Math.min(Math.max(index, 0), words.length - 1);
      }
    } else {
      const duration = audio.duration;
      if (!isFinite(duration) || duration <= 0) return;
      index = Math.min(
        Math.floor((tSync / duration) * words.length),
        words.length - 1
      );
    }
    if (index === currentWordIndex && currentWordEl) return;
    currentWordIndex = index;
    const span = lyricsEl.querySelector(`.word[data-word-index="${index}"]`);
    if (span) {
      span.classList.add("current");
      currentWordEl = span;
    }
  }

  function tickHighlight() {
    if (!audio.paused && words.length > 0) {
      updateHighlight();
    }
    highlightRafId = requestAnimationFrame(tickHighlight);
  }

  function openModal(word, spanEl) {
    modalWord.textContent = word;
    const base = pronunciationMap[word] || word;
    modalReplacement.value = base;
    modal.dataset.replacement = base;
    modal.dataset.charIndex = "";
    renderModalChars();
    modalReplacement.focus();
    modal.dataset.word = word;
    modal.dataset.spanIndex = spanEl?.dataset.wordIndex ?? "";
    modal.dataset.fromMap = spanEl ? "" : "1";
    modal.classList.remove("hidden");
  }

  function closeModal() {
    modal.classList.add("hidden");
  }

  if (modalCharInput) {
    modalCharInput.addEventListener("input", () => {
      const idxStr = modal.dataset.charIndex;
      if (!idxStr) return;
      const idx = Number(idxStr);
      if (!Number.isInteger(idx)) return;
      const base =
        modalReplacement.value ||
        modal.dataset.replacement ||
        modal.dataset.word ||
        "";
      const g = getGraphemeAt(base, idx);
      if (!g) return;
      const newVal = modalCharInput.value || "";
      const before = base.slice(0, g.start);
      const after = base.slice(g.end);
      const next = before + newVal + after;
      modalReplacement.value = next;
      modal.dataset.replacement = next;
      modal.dataset.charIndex = String(g.start);
      renderModalChars();
    });
  }

  function showSaveMessage(message) {
    const el = document.getElementById("saveMessage");
    if (!el) return;
    el.textContent = message;
    el.classList.remove("hidden");
    clearTimeout(showSaveMessage._tid);
    showSaveMessage._tid = setTimeout(() => {
      el.classList.add("hidden");
    }, 5000);
  }

  function savePronunciation() {
    const word = modal.dataset.word;
    const value = modalReplacement.value.trim();
    if (!word) return;
    pronunciationMap[word] = value;
    fetch("/api/pronunciation-map", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key: word, value: value || word }),
    })
      .then((r) => r.json())
      .then((res) => {
        if (res.data) pronunciationMap = res.data;
        if (res.saved_to) {
          pronunciationMapPath = res.saved_to;
          const fileName = res.saved_to.split(/[/\\]/).pop();
          showSaveMessage("ההגייה נשמרה. כדי לעדכן את האודיו: הרץ מחדש את יצירת הספר (ראה מפת הגייה).");
        }
        const spanIndex = modal.dataset.spanIndex;
        if (spanIndex !== undefined && spanIndex !== "") {
          const span = lyricsEl.querySelector(`.word[data-word-index="${spanIndex}"]`);
          if (span) span.classList.toggle("has-fix", !!value);
        }
        renderMapList();
        refreshLyricsFromMap();
      })
      .catch((err) => {
        console.error(err);
        showSaveMessage("שגיאה בשמירה");
      });
    closeModal();
  }

  function removePronunciation() {
    const word = modal.dataset.word;
    if (!word) return;
    delete pronunciationMap[word];
    fetch("/api/pronunciation-map", { method: "GET" })
      .then((r) => r.json())
      .then((json) => {
        const map = json.data || json;
        const next = { ...map };
        delete next[word];
        return fetch("/api/pronunciation-map", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(next),
        });
      })
      .then((r) => r.json())
      .then((res) => {
        if (res.data) pronunciationMap = res.data;
        if (res.saved_to) showSaveMessage("הוסר מהמפה. כדי לעדכן את האודיו: הרץ מחדש את יצירת הספר (ראה מפת הגייה).");
        const spanIndex = modal.dataset.spanIndex;
        if (spanIndex !== undefined && spanIndex !== "") {
          const span = lyricsEl.querySelector(`.word[data-word-index="${spanIndex}"]`);
          if (span) span.classList.remove("has-fix");
        }
        renderMapList();
        refreshLyricsFromMap();
      })
      .catch(console.error);
    closeModal();
  }

  function renderMapList() {
    if (!mapList) return;
    mapList.innerHTML = "";
    updateRegenerateHint();
    const entries = Object.entries(pronunciationMap).filter(([k, v]) => k && v != null);
    if (entries.length === 0) {
      const p = document.createElement("p");
      p.className = "map-empty";
      p.textContent = "אין מילים במפה. לחץ על מילה בטקסט כדי להוסיף.";
      mapList.appendChild(p);
      return;
    }
    entries.sort((a, b) => a[0].localeCompare(b[0], "he"));
    entries.forEach(([key, val]) => {
      const row = document.createElement("div");
      row.className = "map-item";
      row.innerHTML = `<span class="map-item-word">${escapeHtml(key)}</span>
        <span class="map-item-arrow">→</span>
        <span class="map-item-val" dir="rtl">${escapeHtml(val)}</span>
        <button type="button" class="map-item-edit" aria-label="ערוך">✎</button>
        <button type="button" class="map-item-del" aria-label="הסר">✕</button>`;
      row.querySelector(".map-item-edit").addEventListener("click", () => {
        openModal(key, null);
        if (mapPanel) mapPanel.classList.add("hidden");
      });
      row.querySelector(".map-item-del").addEventListener("click", () => {
        if (!confirm(`להסיר את "${key}" מהמפה?`)) return;
        delete pronunciationMap[key];
        fetch("/api/pronunciation-map", { method: "GET" })
          .then((r) => r.json())
          .then((json) => {
            const map = json.data || json;
            const next = { ...map };
            delete next[key];
            return fetch("/api/pronunciation-map", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(next),
            });
          })
          .then((r) => r.json())
          .then((res) => {
            if (res.data) pronunciationMap = res.data;
            renderMapList();
            refreshLyricsFromMap();
            showSaveMessage("הוסר מהמפה. כדי לעדכן את האודיו: הרץ מחדש את יצירת הספר.");
          })
          .catch(console.error);
      });
      mapList.appendChild(row);
    });
  }

  async function updateRegenerateHint() {
    const hint = document.getElementById("regenerateHint");
    const cmdEl = document.getElementById("regenerateCmd");
    if (!hint || !cmdEl) return;
    try {
      const res = await fetch("/api/config");
      const cfg = await res.json();
      const pronPath = cfg.pronunciation_map_path || "pronunciation_map.json";
      const outDir = cfg.output_dir || "output_Audio";
      const epubPath = cfg.epub_path && String(cfg.epub_path).trim();
      if (epubPath) {
        cmdEl.textContent = `python main.py "${epubPath}" -o "${outDir}" --pronunciation-map "${pronPath}"`;
        cmdEl.title = "לחיצה להעתקה";
      } else {
        cmdEl.textContent = `python main.py path/to/book.epub -o "${outDir}" --pronunciation-map "${pronPath}"`;
        cmdEl.title = "הוסף epub_path ל־config_ui.json לקבלת הפקודה המלאה. לחיצה להעתקה.";
      }
      if (!cmdEl.dataset.copyReady) {
        cmdEl.dataset.copyReady = "1";
        cmdEl.addEventListener("click", () => {
          navigator.clipboard.writeText(cmdEl.textContent).then(
            () => showSaveMessage("הפקודה הועתקה ללוח"),
            () => {}
          );
        });
      }
      hint.classList.remove("hidden");
    } catch (e) {
      hint.classList.add("hidden");
    }
  }

  function refreshLyricsFromMap() {
    const id = chapterSelect?.value;
    if (id) selectChapter(id);
  }

  async function loadChapters() {
    const res = await fetch("/api/chapters");
    chapters = await res.json();
    chapterSelect.innerHTML =
      '<option value="">— בחר פרק —</option>' +
      chapters
        .map(
          (ch) =>
            `<option value="${ch.id}">${escapeHtml(ch.title)}</option>`
        )
        .join("");
  }

  async function loadPronunciationMap() {
    const res = await fetch("/api/pronunciation-map");
    const json = await res.json();
    pronunciationMap = (json && json.data) ? json.data : (json || {});
    if (json && json.saved_to) {
      pronunciationMapPath = json.saved_to;
      const hint = document.getElementById("mapPathHint");
      if (hint) {
        const fileName = json.saved_to.split(/[/\\]/).pop();
        hint.textContent = "מפת הגייה: " + fileName + " (תיקונים נשמרים לקובץ זה)";
        hint.classList.remove("hidden");
      }
    }
    renderMapList();
  }

  function escapeHtml(s) {
    const div = document.createElement("div");
    div.textContent = s;
    return div.innerHTML;
  }

  function selectChapter(id) {
    if (!id) {
      noChapter.classList.remove("hidden");
      lyricsEl.classList.add("hidden");
      lyricsEl.innerHTML = "";
      wordTimings = [];
      if (seekBarWrap) seekBarWrap.classList.add("hidden");
      document.body.classList.remove("seek-bar-visible");
      return;
    }
    const ch = chapters.find((c) => c.id === id);
    if (!ch) return;
    noChapter.classList.add("hidden");
    lyricsEl.classList.remove("hidden");
    wordTimings = Array.isArray(ch.timings) ? ch.timings : [];
    renderLyrics(ch.text, wordTimings);
    audio.src = ch.mp3_url;
    audio.load();
    timingScale = 1;
    audio.addEventListener(
      "loadedmetadata",
      () => {
        if (Array.isArray(wordTimings) && wordTimings.length > 0) {
          const ttsDuration = wordTimings[wordTimings.length - 1].time || 0;
          if (ttsDuration > 0 && isFinite(audio.duration) && audio.duration > 0) {
            timingScale = audio.duration / ttsDuration;
          } else {
            timingScale = 1;
          }
        } else {
          timingScale = 1;
        }
        if (seekBarWrap) seekBarWrap.classList.remove("hidden");
        document.body.classList.add("seek-bar-visible");
        if (timeTotal && isFinite(audio.duration)) timeTotal.textContent = formatTime(audio.duration);
        updateSeekBar();
      },
      { once: true }
    );
    currentWordIndex = -1;
    currentWordEl = null;
  }

  function togglePlay() {
    if (audio.paused) {
      audio.play().catch(console.error);
    } else {
      audio.pause();
    }
    updatePlayPauseButtons();
  }

  function restart() {
    audio.currentTime = 0;
    if (audio.paused) updateHighlight();
  }

  chapterSelect.addEventListener("change", () =>
    selectChapter(chapterSelect.value)
  );
  function updatePlayPauseButtons() {
    const label = audio.paused ? "▶ השמע" : "⏸ השהה";
    const icon = audio.paused ? "▶" : "⏸";
    if (btnPlayPause) btnPlayPause.textContent = label;
    if (btnFloatPlayPause) btnFloatPlayPause.textContent = icon;
  }

  btnPlayPause.addEventListener("click", togglePlay);
  if (btnFloatPlayPause) btnFloatPlayPause.addEventListener("click", togglePlay);
  btnRestart.addEventListener("click", restart);
  audio.addEventListener("timeupdate", () => {
    updateHighlight();
    updateSeekBar();
  });
  audio.addEventListener("play", () => {
    updatePlayPauseButtons();
    if (highlightRafId == null) tickHighlight();
  });
  audio.addEventListener("pause", () => {
    updatePlayPauseButtons();
    if (highlightRafId != null) {
      cancelAnimationFrame(highlightRafId);
      highlightRafId = null;
    }
  });
  audio.addEventListener("ended", () => {
    updatePlayPauseButtons();
    if (highlightRafId != null) {
      cancelAnimationFrame(highlightRafId);
      highlightRafId = null;
    }
  });
  modalSave.addEventListener("click", savePronunciation);
  modalRemove.addEventListener("click", removePronunciation);
  modalCancel.addEventListener("click", closeModal);
  if (modalRemoveNiqqud) modalRemoveNiqqud.addEventListener("click", removeNiqqudFromSelectedChar);

  if (modalAutoNiqqud) {
    modalAutoNiqqud.addEventListener("click", async () => {
      const text = (modalReplacement.value || modal.dataset.word || "").trim();
      if (!text) {
        showSaveMessage("הזן מילה או טקסט תחילה");
        return;
      }
      modalAutoNiqqud.disabled = true;
      modalAutoNiqqud.textContent = "… מחכה…";
      const statusEl = document.getElementById("modalAutoNiqqudStatus");
      if (statusEl) {
        statusEl.textContent = "מפעיל נקדן…";
        statusEl.classList.remove("hidden");
      }
      console.log("[NIQUD] שולח בקשה:", text);
      try {
        const ctrl = new AbortController();
        const tid = setTimeout(() => ctrl.abort(), 60000);
        const res = await fetch("/api/niqqud", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
          signal: ctrl.signal,
        });
        clearTimeout(tid);
        const data = await res.json();
        console.log("[NIQUD] תגובה:", res.status, data);
        if (!res.ok) {
          const err = data.error || "שגיאה בניקוד אוטומטי";
          if (statusEl) { statusEl.textContent = err; statusEl.classList.remove("hidden"); }
          showSaveMessage(err);
          return;
        }
        if (data.text) {
          modalReplacement.value = data.text;
          modal.dataset.replacement = data.text;
          renderModalChars();
          const ok = data.success ? "ניקוד הוחל" : "לא נמצא ניקוד – ייתכן שצריך להגדיר את הכלי ב-config";
          if (statusEl) { statusEl.textContent = ok; statusEl.classList.remove("hidden"); }
          showSaveMessage(ok);
        } else {
          if (statusEl) { statusEl.textContent = data.error || "שגיאה"; statusEl.classList.remove("hidden"); }
          showSaveMessage(data.error || "שגיאה");
        }
      } catch (e) {
        console.error("[NIQUD] שגיאה:", e);
        const msg = e.name === "AbortError" ? "הבקשה ארכה יותר מדי – נסה שוב" : ("שגיאה: " + (e.message || "לא ניתן להתחבר"));
        if (statusEl) { statusEl.textContent = msg; statusEl.classList.remove("hidden"); }
        showSaveMessage(msg);
      } finally {
        modalAutoNiqqud.disabled = false;
        modalAutoNiqqud.textContent = "✨ ניקוד אוטומטי";
        if (statusEl) setTimeout(() => { statusEl.classList.add("hidden"); statusEl.textContent = ""; }, 8000);
      }
    });
  }

  if (modalPaste) {
    modalPaste.addEventListener("click", async () => {
      try {
        const text = await navigator.clipboard.readText();
        if (text && typeof text === "string") {
          modalReplacement.value = text.trim();
          modal.dataset.replacement = modalReplacement.value;
          renderModalChars();
        }
      } catch (e) {
        console.warn("הדבקה נכשלה (נדרשת הרשאה):", e);
      }
    });
  }
  modalReplacement.addEventListener("keydown", (e) => {
    if (e.key === "Enter") savePronunciation();
    if (e.key === "Escape") closeModal();
  });

  if (btnSeekBack) btnSeekBack.addEventListener("click", () => seekBy(-15));
  if (btnSeekFwd) btnSeekFwd.addEventListener("click", () => seekBy(15));

  document.addEventListener("selectionchange", updateNiqqudSelectionButton);
  if (lyricsEl) lyricsEl.addEventListener("mouseup", updateNiqqudSelectionButton);

  if (btnNiqqudSelection) {
    btnNiqqudSelection.addEventListener("click", async () => {
      const sel = getSelectionInLyrics();
      if (!sel) {
        showSaveMessage("סמן משפט בטקסט תחילה");
        return;
      }
      btnNiqqudSelection.disabled = true;
      btnNiqqudSelection.textContent = "… מחכה…";
      try {
        const ctrl = new AbortController();
        const tid = setTimeout(() => ctrl.abort(), 60000);
        const res = await fetch("/api/niqqud", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: sel.text }),
          signal: ctrl.signal,
        });
        clearTimeout(tid);
        const data = await res.json();
        if (!res.ok) {
          showSaveMessage(data.error || "שגיאה בניקוד אוטומטי");
          return;
        }
        if (data.text) {
          const getWords = (txt) => {
            const tokens = tokenizeHebrewText(txt.trim());
            return tokens.filter((t) => !t.isSpace && /[\u0590-\u05FF]/.test(t.text)).map((t) => t.text);
          };
          const origWords = getWords(sel.text);
          const vocalWords = getWords(data.text);
          const toSave = {};
          const n = Math.min(origWords.length, vocalWords.length);
          const hasNiqqud = (s) => /[\u05B0-\u05BD\u05BF]/.test(s);
          for (let i = 0; i < n; i++) {
            const o = origWords[i];
            const v = vocalWords[i];
            if (!o || !v) continue;
            if (o !== v || hasNiqqud(v)) toSave[o] = v;
          }
          if (Object.keys(toSave).length > 0) {
            const mapRes = await fetch("/api/pronunciation-map", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(toSave),
            });
            const mapJson = await mapRes.json();
            if (mapJson.data) {
              Object.assign(pronunciationMap, mapJson.data);
              renderMapList();
            }
            refreshLyricsFromMap();
            showSaveMessage("ניקוד הוחל ונשמר במפת ההגייה");
          } else {
            sel.range.deleteContents();
            sel.range.insertNode(document.createTextNode(data.text));
            showSaveMessage("ניקוד הוחל על הבחירה");
          }
        } else {
          showSaveMessage(data.error || "לא נמצא ניקוד");
        }
      } catch (e) {
        showSaveMessage(e.name === "AbortError" ? "הבקשה ארכה יותר מדי" : "שגיאה: " + (e.message || "לא ניתן להתחבר"));
      } finally {
        btnNiqqudSelection.disabled = false;
        btnNiqqudSelection.textContent = "✨ ניקוד על הבחירה";
        updateNiqqudSelectionButton();
      }
    });
  }

  if (seekBar) {
    seekBar.addEventListener("input", () => {
      isSeeking = true;
      const d = audio.duration;
      if (isFinite(d) && d > 0) {
        const pct = parseFloat(seekBar.value) || 0;
        audio.currentTime = (pct / 100) * d;
        if (timeCurrent) timeCurrent.textContent = formatTime(audio.currentTime);
      }
    });
    seekBar.addEventListener("change", () => {
      isSeeking = false;
      updateSeekBar();
      updateHighlight();
    });
    seekBar.addEventListener("mouseup", () => { isSeeking = false; });
    seekBar.addEventListener("touchend", () => { isSeeking = false; });
  }

  if (btnShowMap && mapPanel) {
    btnShowMap.addEventListener("click", () => {
      mapPanel.classList.toggle("hidden");
      if (!mapPanel.classList.contains("hidden")) renderMapList();
    });
  }

  if (syncOffsetInput) {
    const saved = localStorage.getItem(SYNC_OFFSET_KEY);
    if (saved != null) {
      const n = parseFloat(saved);
      if (!isNaN(n)) syncOffsetInput.value = n;
    } else {
      syncOffsetInput.value = 0.3;
    }
    syncOffsetInput.addEventListener("change", () => {
      localStorage.setItem(SYNC_OFFSET_KEY, String(syncOffsetInput.valueAsNumber || 0));
    });
  }

  (function init() {
    buildNiqqudPalette();
    updatePlayPauseButtons();
    selectChapter("");
    loadPronunciationMap().then(() => {
      loadChapters().then(() => {
        if (chapters.length > 0) {
          chapterSelect.value = chapters[0].id;
          selectChapter(chapters[0].id);
        }
      });
    });
  })();
})();
