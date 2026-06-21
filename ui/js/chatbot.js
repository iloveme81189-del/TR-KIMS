/**
 * KIMS TariffAI — Main UI Controller
 * ui/js/chatbot.js
 * Handles all DOM interactions, message rendering, modal logic, voice, and file loading.
 * Depends on: state.js, api.js
 */

/* ══════════════════════════════════════════════════════════════════
   INIT
   ══════════════════════════════════════════════════════════════════ */
document.addEventListener('DOMContentLoaded', async () => {
  const cfg = await State.loadConfig();

  // Date display
  const d = document.getElementById('dateDisplay');
  if (d) d.textContent = new Date().toLocaleDateString('en-IN', { weekday:'long', year:'numeric', month:'long', day:'numeric' });

  // Dynamic greeting
  const hour = new Date().getHours();
  let greeting = 'Good evening';
  if (hour >= 5 && hour < 12) greeting = 'Good morning';
  else if (hour >= 12 && hour < 17) greeting = 'Good afternoon';
  const welcomeTitle = document.getElementById('welcomeTitle');
  if (welcomeTitle) welcomeTitle.innerHTML = `${greeting}, GM 👋`;

  // Pre-fill settings from localStorage
  const apiKeyEl = document.getElementById('apiKeyInput');
  if (apiKeyEl) apiKeyEl.value = State.get('apiKey');

  // Render history sidebar from config
  renderHistoryList(cfg.history_samples || []);

  // Render model options from config
  renderModelOptions(cfg.ai?.models || []);

  // Close menus on outside click
  document.addEventListener('click', handleOutsideClick);
});

/* ══════════════════════════════════════════════════════════════════
   SIDEBAR
   ══════════════════════════════════════════════════════════════════ */
function toggleSidebar() {
  document.getElementById('sidebar').classList.toggle('open');
}

/* ── History List ───────────────────────────────────────────────── */
function renderHistoryList(items) {
  const list = document.getElementById('historyList');
  if (!list) return;
  const colorMap = {
    blue:'rgba(26,86,219,0.10)', green:'rgba(14,165,114,0.10)',
    amber:'rgba(245,158,11,0.12)', purple:'rgba(124,58,237,0.10)', teal:'rgba(8,145,178,0.10)'
  };
  const fgMap = {
    blue:'var(--blue)', green:'var(--green)', amber:'var(--amber)', purple:'var(--purple)', teal:'var(--teal)'
  };
  list.innerHTML = items.map((h, i) => `
    <div class="history-item${i===0?' active':''}"
         onclick="loadHistory(this,'${h.title}')" id="hist-${i}">
      <div class="history-icon"
           style="--sh-bg:${colorMap[h.color]||colorMap.blue};--sh-color:${fgMap[h.color]||fgMap.blue}">
        <span style="font-size:13px">${h.icon||'📋'}</span>
      </div>
      <div class="history-text">
        <div class="history-title">${h.title}</div>
        <div class="history-meta">${h.date} · ${h.meta}</div>
      </div>
    </div>`).join('');
}

function loadHistory(el, title) {
  document.querySelectorAll('.history-item').forEach(i => i.classList.remove('active'));
  el.classList.add('active');
  showToast(`📂 Loaded: ${title}`);
  newChat();
  setTimeout(() => addBotMessage(`📂 Resumed analysis: **${title}**\n\nWhat would you like to explore further?`), 200);
}

/* ══════════════════════════════════════════════════════════════════
   NEW CHAT
   ══════════════════════════════════════════════════════════════════ */
function newChat() {
  State.clearSession();
  document.getElementById('messages').innerHTML = '';
  document.getElementById('welcomeState').style.display = 'flex';
  const strip = document.getElementById('filePreviewStrip');
  strip.style.display = 'none';
  strip.innerHTML = '';
}

/* ══════════════════════════════════════════════════════════════════
   QUICK PROMPTS
   ══════════════════════════════════════════════════════════════════ */
function sendQuick(text) {
  document.getElementById('msgInput').value = text;
  sendMessage();
}

/* ══════════════════════════════════════════════════════════════════
   MESSAGE RENDERING
   ══════════════════════════════════════════════════════════════════ */
function addUserMessage(text) {
  hideWelcome();
  const time     = now();
  const initials = State.get('user').name.split(' ').map(n=>n[0]).slice(0,2).join('');
  append(`<div class="msg user">
    <div class="msg-avatar">${initials}</div>
    <div>
      <div class="msg-bubble">${esc(text)}</div>
      <div class="msg-time">${time}</div>
    </div>
  </div>`);
}

function addBotMessage(text, extraHTML = '') {
  hideWelcome();
  append(`<div class="msg bot">
    ${botAvatarSVG()}
    <div style="flex:1;min-width:0">
      <div class="msg-bubble">${fmt(text)}${extraHTML}</div>
      <div class="msg-time">${now()}</div>
    </div>
  </div>`);
}

function addTypingIndicator() {
  hideWelcome();
  const div = document.createElement('div');
  div.className = 'msg bot'; div.id = 'typing-indicator';
  div.innerHTML = `${botAvatarSVG()}
    <div class="msg-bubble">
      <div class="typing"><span></span><span></span><span></span></div>
    </div>`;
  document.getElementById('messages').appendChild(div);
  scrollBottom();
}

function removeTyping() {
  const t = document.getElementById('typing-indicator');
  if (t) t.remove();
}

function hideWelcome() {
  const ws = document.getElementById('welcomeState');
  if (ws) ws.style.display = 'none';
}

function append(html) {
  const m = document.getElementById('messages');
  const d = document.createElement('div');
  d.innerHTML = html;
  m.appendChild(d.firstElementChild);
  scrollBottom();
}

function scrollBottom() {
  const m = document.getElementById('messages');
  m.scrollTop = m.scrollHeight;
}

// Helpers
function botAvatarSVG() {
  return `<div class="msg-avatar" style="background:linear-gradient(135deg,var(--blue),var(--purple));color:white">
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none">
      <rect x="3" y="8" width="18" height="13" rx="3" stroke="white" stroke-width="2"/>
      <path d="M8 8V6a4 4 0 0 1 8 0v2" stroke="white" stroke-width="2"/>
      <circle cx="9" cy="14" r="1.5" fill="white"/>
      <circle cx="15" cy="14" r="1.5" fill="white"/>
    </svg>
  </div>`;
}

function fmt(text) {
  return text
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\[HIGH\]/g,   '<span style="color:var(--rose);font-weight:800">[HIGH]</span>')
    .replace(/\[MEDIUM\]/g, '<span style="color:var(--amber);font-weight:800">[MEDIUM]</span>')
    .replace(/\[LOW\]/g,    '<span style="color:var(--green);font-weight:800">[LOW]</span>')
    .replace(/⚠️/g, '<span style="color:var(--amber)">⚠️</span>')
    .replace(/❌/g,  '<span style="color:var(--rose)">❌</span>')
    .replace(/✅/g,  '<span style="color:var(--green)">✅</span>')
    .replace(/🔴/g,  '<span>🔴</span>')
    .replace(/\n/g, '<br>')
    // Markdown table → HTML table
    .replace(/\n?\|(.+)\|\n\|[-| ]+\|\n((?:\|.+\|\n?)+)/gm, renderTable);
}

function renderTable(match, headerRow, bodyRows) {
  const headers = headerRow.split('|').map(s=>s.trim()).filter(Boolean);
  const rows    = bodyRows.trim().split('\n').map(r =>
    r.split('|').map(s=>s.trim()).filter(Boolean)
  );
  const thead = '<thead><tr>' + headers.map(h=>`<th>${h}</th>`).join('') + '</tr></thead>';
  const tbody = '<tbody>' + rows.map(r =>
    '<tr>' + r.map(c => {
      const cls = c.includes('✅')||c.includes('+')&&!c.includes('⚠️') ? 'cell-green'
                : c.includes('⚠️')||c.includes('Mod') ? 'cell-amber'
                : c.includes('❌')||c.includes('🔴') ? 'cell-rose' : '';
      return `<td class="${cls}">${c}</td>`;
    }).join('') + '</tr>'
  ).join('') + '</tbody>';
  return `<table class="msg-table">${thead}${tbody}</table>`;
}

function esc(s) {
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function now() {
  return new Date().toLocaleTimeString('en-IN', { hour:'2-digit', minute:'2-digit' });
}

/* ══════════════════════════════════════════════════════════════════
   SEND MESSAGE
   ══════════════════════════════════════════════════════════════════ */
async function sendMessage() {
  const input = document.getElementById('msgInput');
  const text  = input.value.trim();
  if (!text) return;

  input.value = ''; autoResize(input);
  addUserMessage(text);
  addTypingIndicator();
  State.pushMessage('user', text);

  try {
    // Check if this is a ML analysis request
    const wantsML = /ml|model|predict|cluster|pattern|sklearn|machine learn/i.test(text);

    const response = await callAI(text);
    removeTyping();

    // Determine action chips to show
    const wantsExcel = /excel|spreadsheet|export|download/i.test(text);
    const wantsPDF   = /pdf|report|print/i.test(text);
    const hasData    = /compare|vs|tariff|price|rate|package|cghs/i.test(text);

    let mlBadge = wantsML
      ? `<div class="ml-badge">🤖 scikit-learn analysis attached</div>` : '';

    let chips = `<div class="msg-actions">
      ${(wantsExcel || hasData) ? `<span class="action-chip green" onclick="exportExcel()">📊 Download Excel</span>` : ''}
      ${(wantsPDF || hasData)   ? `<span class="action-chip" onclick="exportPDF()">📄 Download PDF</span>` : ''}
      <span class="action-chip amber" onclick="copyBubble(this)">📋 Copy</span>
    </div>`;

    addBotMessage(response, mlBadge + chips);
    State.pushMessage('assistant', response);

  } catch (err) {
    removeTyping();
    addBotMessage(`⚠️ **Error**: ${esc(err.message || 'Could not reach AI.')}\n\nCheck your Gemini API key in ⚙️ Settings.`);
  }
}

function handleKey(e) {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
}

function autoResize(el) {
  el.style.height = 'auto';
  el.style.height = Math.min(el.scrollHeight, 120) + 'px';
}

/* ══════════════════════════════════════════════════════════════════
   TARIFF FILE LOADING (local tariff/ folder)
   ══════════════════════════════════════════════════════════════════ */
let selectedTariffNames = new Set();

async function openTariffPicker() {
  const cfg   = State.getConfig() || {};
  const files = cfg.tariff?.demo_files || [];
  const list  = document.getElementById('driveFilesList');
  selectedTariffNames.clear();

  list.innerHTML = files.map(f => `
    <div class="drive-file-row" data-name="${f.name}" onclick="toggleTariffFile(this,'${f.name}')">
      <div class="drive-file-icon">📊</div>
      <div>
        <div class="drive-file-name">${f.name}</div>
        <div class="drive-file-size">${f.size} · ${f.unit}</div>
      </div>
      <div style="margin-left:auto;width:10px;height:10px;border-radius:50%;background:${f.color||'#1a56db'}"></div>
    </div>`).join('');

  document.getElementById('driveOverlay').classList.add('open');
}

function toggleTariffFile(el, name) {
  el.classList.toggle('selected');
  if (selectedTariffNames.has(name)) selectedTariffNames.delete(name);
  else selectedTariffNames.add(name);
}

async function loadSelectedTariffFiles() {
  if (!selectedTariffNames.size) { showToast('Select at least one tariff file'); return; }
  closeDriveModal();

  const cfg   = State.getConfig() || {};
  const files = (cfg.tariff?.demo_files || []).filter(f => selectedTariffNames.has(f.name));

  // Attempt to load CSV from tariff/ folder
  const loaded = [];
  for (const f of files) {
    try {
      const res  = await fetch(`TARIFF/${f.name}`);
      const text = await res.text();
      const data = parseCSV(text);
      loaded.push({ ...f, data });
    } catch {
      // File not accessible — use file metadata only (still useful for demo)
      loaded.push({ ...f, data: null });
    }
  }

  State.set('loadedTariffs', loaded);

  // Show file chips
  const strip = document.getElementById('filePreviewStrip');
  strip.style.display = 'flex';
  strip.innerHTML = '';
  loaded.forEach(f => {
    const chip = document.createElement('div');
    chip.className = 'file-chip';
    chip.innerHTML = `📊 ${f.unit || f.name.split('_')[1] || f.name} <span class="file-chip-remove" onclick="removeTariffChip(this,'${f.name}')">✕</span>`;
    strip.appendChild(chip);
  });

  hideWelcome();
  const dataLoaded = loaded.filter(f => f.data).length;
  addBotMessage(
    `✅ **${loaded.length} tariff file(s) loaded from \`tariff/\` folder:**\n${loaded.map(f=>`• ${f.name} — ${f.unit}`).join('\n')}\n\n${dataLoaded > 0 ? `${dataLoaded} file(s) parsed with full data. ` : ''}What would you like to analyze?`,
    `<div class="msg-actions">
      <span class="action-chip" onclick="sendQuick('Compare prices across all loaded tariff sheets for the top 20 procedures')">📊 Compare All</span>
      <span class="action-chip green" onclick="sendQuick('Find procedures where our price is above CGHS rates by more than 40%')">🎯 CGHS Gap</span>
      <span class="action-chip amber" onclick="sendQuick('Run scikit-learn cluster analysis on the tariff data and identify pricing patterns')">🤖 ML Analysis</span>
    </div>`
  );
}

function removeTariffChip(el, name) {
  const tariffs = State.get('loadedTariffs').filter(t => t.name !== name);
  State.set('loadedTariffs', tariffs);
  el.parentElement.remove();
  const strip = document.getElementById('filePreviewStrip');
  if (strip.children.length === 0) strip.style.display = 'none';
}

// Simple CSV parser
function parseCSV(text) {
  const lines = text.trim().split('\n');
  if (lines.length < 2) return [];
  const headers = lines[0].split(',').map(h => h.trim().replace(/^"|"$/g,''));
  return lines.slice(1).map(line => {
    const vals = line.split(',').map(v => v.trim().replace(/^"|"$/g,''));
    const row = {};
    headers.forEach((h, i) => row[h] = vals[i] || '');
    return row;
  });
}

/* ══════════════════════════════════════════════════════════════════
   FILE UPLOAD (drag / click)
   ══════════════════════════════════════════════════════════════════ */
function triggerFileUpload() {
  closeAttachMenu();
  document.getElementById('fileInput').click();
}

function handleFileUpload(files) {
  const strip = document.getElementById('filePreviewStrip');
  strip.style.display = 'flex';
  const current = State.get('files') || [];
  Array.from(files).forEach(f => {
    // Read the file contents immediately when attached
    const reader = new FileReader();
    reader.onload = (e) => {
      current.push({ name: f.name, content: e.target.result });
      State.set('files', current);
    };
    reader.readAsText(f);

    const chip = document.createElement('div');
    chip.className = 'file-chip';
    chip.innerHTML = `📄 ${f.name} <span class="file-chip-remove" onclick="removeFileChip(this,'${f.name}')">✕</span>`;
    strip.appendChild(chip);
  });
  showToast(`✅ ${files.length} file(s) attached`);
}

function removeFileChip(el, name) {
  State.set('files', State.get('files').filter(f => f.name !== name));
  el.parentElement.remove();
  const strip = document.getElementById('filePreviewStrip');
  if (strip.children.length === 0) strip.style.display = 'none';
}

/* ══════════════════════════════════════════════════════════════════
   EXPORT
   ══════════════════════════════════════════════════════════════════ */
function exportExcel() {
  showToast('📊 Preparing Excel export… (connect api_server.py to enable download)');
}

function exportPDF() {
  showToast('📄 Preparing PDF report… (connect api_server.py to enable download)');
}

function copyBubble(el) {
  const bubble = el.closest('.msg-bubble');
  if (bubble) {
    navigator.clipboard.writeText(bubble.innerText)
      .then(() => showToast('📋 Copied to clipboard'));
  }
}

/* ══════════════════════════════════════════════════════════════════
   ATTACH MENU
   ══════════════════════════════════════════════════════════════════ */
function toggleAttachMenu() {
  document.getElementById('attachMenu').classList.toggle('open');
  document.getElementById('modelMenu').classList.remove('open');
}

function closeAttachMenu() {
  document.getElementById('attachMenu').classList.remove('open');
}

function handleOutsideClick(e) {
  if (!e.target.closest('#attachBtn') && !e.target.closest('#attachMenu')) closeAttachMenu();
  if (!e.target.closest('.model-wrap')) document.getElementById('modelMenu').classList.remove('open');
}

/* ══════════════════════════════════════════════════════════════════
   MODEL SELECTOR (drop-up)
   ══════════════════════════════════════════════════════════════════ */
function renderModelOptions(models) {
  const menu = document.getElementById('modelMenu');
  if (!menu || !models.length) return;
  menu.innerHTML = models.map((m, i) => `
    <div class="model-option${i===0?' selected':''}"
         onclick="selectModel('${m.id}','${m.short}',this)">
      <div class="model-dot" style="background:${m.dot}"></div>
      <div class="model-label">${m.label}</div>
      <span class="model-tag">${m.tier}</span>
    </div>`).join('');
}

function toggleModelMenu() {
  document.getElementById('modelMenu').classList.toggle('open');
  closeAttachMenu();
}

function selectModel(modelId, label, el) {
  State.set('model', modelId);
  document.getElementById('selectedModelLabel').textContent = label;
  document.getElementById('topbarModel').textContent = 'Gemini ' + modelId.replace('gemini-','').replace(/-/g,' ');
  document.querySelectorAll('.model-option').forEach(o => o.classList.remove('selected'));
  el.classList.add('selected');
  document.getElementById('modelMenu').classList.remove('open');
  showToast(`✅ Model: ${label}`);
}

/* ══════════════════════════════════════════════════════════════════
   VOICE / MIC
   ══════════════════════════════════════════════════════════════════ */
function toggleMic() {
  if (!('webkitSpeechRecognition' in window) && !('SpeechRecognition' in window)) {
    showToast('⚠️ Voice not supported. Try Chrome or Edge.'); return;
  }
  State.get('isRecording') ? stopMic() : startMic();
}

function startMic() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const rec = new SR();
  rec.lang = 'en-IN'; rec.continuous = false; rec.interimResults = true;
  rec.onstart = () => {
    State.set('isRecording', true);
    const btn = document.getElementById('micBtn');
    btn.classList.add('recording');
    btn.innerHTML = '<div class="voice-wave"><span></span><span></span><span></span><span></span><span></span></div>';
    showToast('🎤 Listening… speak now');
  };
  rec.onresult = e => {
    document.getElementById('msgInput').value =
      Array.from(e.results).map(r => r[0].transcript).join('');
  };
  rec.onend  = () => stopMic();
  rec.onerror = () => stopMic();
  State.set('recognition', rec);
  rec.start();
}

function stopMic() {
  State.get('recognition')?.stop();
  State.set('isRecording', false);
  const btn = document.getElementById('micBtn');
  btn.classList.remove('recording');
  btn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none">
    <rect x="9" y="2" width="6" height="12" rx="3" stroke="currentColor" stroke-width="2"/>
    <path d="M5 10a7 7 0 0 0 14 0" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
    <path d="M12 19v3M9 22h6" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
  </svg>`;
}

/* ══════════════════════════════════════════════════════════════════
   MODALS
   ══════════════════════════════════════════════════════════════════ */
function closeDriveModal(e) {
  if (!e || e.target === document.getElementById('driveOverlay'))
    document.getElementById('driveOverlay').classList.remove('open');
}

function openSettingsModal() {
  document.getElementById('apiKeyInput').value    = State.get('apiKey');
  document.getElementById('driveFolderInput').value = State.get('driveFolder');
  document.getElementById('hospitalInput').value  = State.get('hospitalName');
  document.getElementById('settingsOverlay').classList.add('open');
}

function closeSettingsModal(e) {
  if (!e || e.target === document.getElementById('settingsOverlay'))
    document.getElementById('settingsOverlay').classList.remove('open');
}

function saveSettings() {
  State.set('apiKey',      document.getElementById('apiKeyInput').value.trim());
  State.set('driveFolder', document.getElementById('driveFolderInput').value.trim());
  State.set('hospitalName',document.getElementById('hospitalInput').value.trim() || 'TR-KIMS Hospital');
  State.persistUser();
  closeSettingsModal();
  showToast('✅ Settings saved');
}

function openSwitchUserModal() {
  document.getElementById('switchUserOverlay').classList.add('open');
}

function closeSwitchUserModal(e) {
  if (!e || e.target === document.getElementById('switchUserOverlay'))
    document.getElementById('switchUserOverlay').classList.remove('open');
}

function switchUser() {
  const name = document.getElementById('newUserName').value.trim();
  const id   = document.getElementById('newUserId').value.trim();
  const unit = document.getElementById('newUserUnit').value.trim();
  if (!name) { showToast('Enter user name'); return; }
  State.set('user', { name, id, unit, role: `GM · ${unit || 'All Units'}` });
  const initials = name.split(' ').map(n=>n[0]).slice(0,2).join('').toUpperCase();
  document.getElementById('userAvatar').textContent = initials;
  document.getElementById('userNameDisplay').textContent = name;
  closeSwitchUserModal();
  showToast(`✅ Switched to ${name}`);
}

// Search history
function openSearchModal() {
  document.getElementById('searchOverlay').classList.add('open');
  document.getElementById('searchInput').value = '';
  renderSearchResults('');
}

function closeSearchModal(e) {
  if (!e || e.target === document.getElementById('searchOverlay'))
    document.getElementById('searchOverlay').classList.remove('open');
}

function filterHistory(q) { renderSearchResults(q); }

function renderSearchResults(q) {
  const cfg   = State.getConfig() || {};
  const items = cfg.history_samples || [];
  const filtered = q
    ? items.filter(h => h.title.toLowerCase().includes(q.toLowerCase()) || h.meta.toLowerCase().includes(q.toLowerCase()))
    : items;
  document.getElementById('searchResults').innerHTML = filtered.length
    ? filtered.map(h => `
        <div style="padding:10px 0;border-bottom:1px solid var(--line);cursor:pointer"
             onclick="loadFromSearch('${h.title}')">
          <div style="font-size:12px;font-weight:700">${h.title}</div>
          <div style="font-size:11px;color:var(--muted);margin-top:2px">${h.date} · ${h.meta}</div>
        </div>`).join('')
    : '<div style="color:var(--muted);font-size:12px">No matches found</div>';
}

function loadFromSearch(title) {
  closeSearchModal();
  loadHistory({ classList:{ add:()=>{}, remove:()=>{} } }, title);
}

/* ══════════════════════════════════════════════════════════════════
   TOAST
   ══════════════════════════════════════════════════════════════════ */
function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 3000);
}

/* Expose globals for inline HTML onclick handlers */
window.toggleSidebar   = toggleSidebar;
window.newChat         = newChat;
window.sendQuick       = sendQuick;
window.sendMessage     = sendMessage;
window.handleKey       = handleKey;
window.autoResize      = autoResize;
window.loadHistory     = loadHistory;
window.openTariffPicker= openTariffPicker;
window.toggleTariffFile= toggleTariffFile;
window.loadSelectedTariffFiles = loadSelectedTariffFiles;
window.removeTariffChip = removeTariffChip;
window.triggerFileUpload= triggerFileUpload;
window.handleFileUpload = handleFileUpload;
window.removeFileChip   = removeFileChip;
window.exportExcel      = exportExcel;
window.exportPDF        = exportPDF;
window.copyBubble       = copyBubble;
window.toggleAttachMenu = toggleAttachMenu;
window.closeAttachMenu  = closeAttachMenu;
window.toggleModelMenu  = toggleModelMenu;
window.selectModel      = selectModel;
window.toggleMic        = toggleMic;
window.closeDriveModal  = closeDriveModal;
window.openSettingsModal= openSettingsModal;
window.closeSettingsModal=closeSettingsModal;
window.saveSettings     = saveSettings;
window.openSwitchUserModal= openSwitchUserModal;
window.closeSwitchUserModal=closeSwitchUserModal;
window.switchUser       = switchUser;
window.openSearchModal  = openSearchModal;
window.closeSearchModal = closeSearchModal;
window.filterHistory    = filterHistory;
window.loadFromSearch   = loadFromSearch;
window.showToast        = showToast;
