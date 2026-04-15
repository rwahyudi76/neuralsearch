/* ============================================================
   NeuralSearch Dashboard — main.js
   Theme toggle, filter chips, WebSocket progress, utilities
   ============================================================ */

// ── Theme ────────────────────────────────────────────────────
// Runs immediately (before DOMContentLoaded) to prevent flash of wrong theme.
(function initTheme() {
  const stored = localStorage.getItem('ns-theme') || 'dark';
  document.documentElement.setAttribute('data-theme', stored);
  // Sync button label once DOM is ready
  document.addEventListener('DOMContentLoaded', () => {
    const btn = document.getElementById('themeToggle');
    if (btn) btn.textContent = stored === 'dark' ? '☀ Light mode' : '☾ Dark mode';
  });
})();

function toggleTheme() {
  const current = document.documentElement.getAttribute('data-theme') || 'dark';
  const next = current === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem('ns-theme', next);
  const btn = document.getElementById('themeToggle');
  if (btn) btn.textContent = next === 'dark' ? '☀ Light mode' : '☾ Dark mode';
}

// ── Filter chips ─────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  // Language filter chips
  const chips = document.querySelectorAll('.chip[data-lang]');
  const langInput = document.getElementById('langFilter');

  chips.forEach(chip => {
    chip.addEventListener('click', () => {
      chips.forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      if (langInput) {
        langInput.value = chip.dataset.lang;
        // Trigger HTMX re-search if there's a query
        const qi = document.getElementById('search-input');
        if (qi && qi.value.trim()) {
          htmx.trigger(document.getElementById('search-form'), 'submit');
        }
      }
    });
  });

  // Keyboard shortcut hint
  document.addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
      e.preventDefault();
      const qi = document.getElementById('search-input');
      if (qi) qi.focus();
    }
  });
});

// ── Indexing progress — WebSocket with polling fallback ──────

/**
 * Called by index_manager.html after the HTMX swap inserts index_started.html.
 * Reads the job_id from the newly inserted card and opens a WebSocket.
 * Falls back to polling /api/v1/index/status?job_id=... if WS fails.
 */
function startIndexProgress(evt) {
  // The swapped-in fragment may contain a card with data-job-id
  const target  = evt && evt.detail && evt.detail.target;
  if (!target) return;
  const card    = target.querySelector('[data-job-id]');
  if (!card) return;
  const jobId   = card.dataset.jobId;
  if (!jobId) return;

  const apiBase = (window.__NS_API_URL__ || '').replace(/\/$/, '');
  const wsBase  = apiBase.replace(/^http/, 'ws') || 'ws://' + location.hostname + ':8090';

  // Show progress container
  const wrap = document.getElementById('progress-wrap');
  if (wrap) wrap.style.display = 'block';

  connectProgressWs(jobId, wsBase);
}

// ── WebSocket — real-time indexing progress ──────────────────
let progressWs    = null;
let _pollInterval = null;

function connectProgressWs(jobId, wsBase) {
  if (progressWs) progressWs.close();
  if (_pollInterval) { clearInterval(_pollInterval); _pollInterval = null; }

  const url = `${wsBase}/api/v1/index/stream?job_id=${encodeURIComponent(jobId)}`;
  let wsConnected = false;

  try {
    progressWs = new WebSocket(url);
  } catch (_) {
    // WebSocket constructor itself can throw in restricted environments
    _startPollingFallback(jobId);
    return;
  }

  // Give the socket 3 s to connect; if it never opens, fall back to polling
  const wsTimeout = setTimeout(() => {
    if (!wsConnected && progressWs) {
      progressWs.close();
      _startPollingFallback(jobId);
    }
  }, 3000);

  progressWs.onopen = () => {
    wsConnected = true;
    clearTimeout(wsTimeout);
  };

  progressWs.onmessage = (e) => {
    try {
      const msg = JSON.parse(e.data);
      handleProgressEvent(msg);
    } catch (_) {}
  };

  progressWs.onerror = () => {
    clearTimeout(wsTimeout);
    if (!wsConnected) {
      // WS not supported or server not running — fall back to polling
      _startPollingFallback(jobId);
    } else {
      showStatusBadge('error', 'Connection error');
    }
  };

  progressWs.onclose = () => {
    progressWs = null;
  };
}

/**
 * Polling fallback: calls the REST status endpoint every 2 s until
 * the job completes or errors, then stops.
 */
function _startPollingFallback(jobId) {
  const apiBase = (window.__NS_API_URL__ || '').replace(/\/$/, '')
               || location.protocol + '//' + location.hostname + ':8090';
  const url = `${apiBase}/api/v1/index/status?job_id=${encodeURIComponent(jobId)}`;

  showStatusBadge('indexing', 'Polling…');

  _pollInterval = setInterval(async () => {
    try {
      const resp = await fetch(url);
      if (!resp.ok) { clearInterval(_pollInterval); return; }
      const msg  = await resp.json();
      handleProgressEvent(msg);
      if (msg.type === 'complete' || msg.type === 'error') {
        clearInterval(_pollInterval);
        _pollInterval = null;
      }
    } catch (_) {
      // API unreachable — stop polling silently
      clearInterval(_pollInterval);
      _pollInterval = null;
      showStatusBadge('error', 'Unreachable');
    }
  }, 2000);
}

function handleProgressEvent(msg) {
  const bar     = document.getElementById('index-progress-bar');
  const text    = document.getElementById('index-status-text');
  const wrap    = document.getElementById('progress-wrap');

  if (!bar || !text) return;

  if (msg.type === 'progress') {
    const pct = Math.round(msg.percent || 0);
    if (wrap) wrap.style.display = 'block';
    bar.style.width = `${pct}%`;
    text.textContent = `Indexing ${pct}% — ${msg.current_file || ''}`;
    showStatusBadge('indexing', `${pct}%`);
  } else if (msg.type === 'complete') {
    bar.style.width = '100%';
    text.textContent = `Indexed ${msg.total} files in ${(msg.duration_ms / 1000).toFixed(1)}s`;
    showStatusBadge('indexed', 'Indexed');
    setTimeout(() => {
      if (wrap) wrap.style.display = 'none';
      // Refresh workspace list via HTMX
      const wsList = document.getElementById('workspace-list');
      if (wsList) htmx.trigger(wsList, 'refresh');
    }, 1500);
  } else if (msg.type === 'error') {
    text.textContent = `Error: ${msg.message}`;
    showStatusBadge('error', 'Error');
  }
}

function showStatusBadge(state, text) {
  const badge = document.getElementById('global-status');
  if (!badge) return;
  badge.className = `status-badge status-${state}`;
  const icons = { indexed: '✓', indexing: '⏳', error: '✗', 'not-indexed': '○' };
  badge.innerHTML = state === 'indexing'
    ? `<span class="pulse"></span> ${text}`
    : `${icons[state] || ''} ${text}`;
}

// ── Copy to clipboard ────────────────────────────────────────
function copyToClipboard(text) {
  navigator.clipboard.writeText(text).then(() => {
    showToast('Copied to clipboard');
  }).catch(() => {
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
    showToast('Copied to clipboard');
  });
}

// ── Toast notifications ──────────────────────────────────────
function showToast(message, type = 'success') {
  const existing = document.querySelector('.ns-toast');
  if (existing) existing.remove();

  const toast = document.createElement('div');
  toast.className = 'ns-toast';
  toast.style.cssText = `
    position: fixed; bottom: 24px; right: 24px; z-index: 9999;
    background: var(--surface-high); border: 1px solid var(--border);
    border-left: 3px solid ${type === 'success' ? '#22C55E' : '#EF4444'};
    border-radius: var(--r-md); padding: 12px 18px;
    font-size: 13px; color: var(--text-primary);
    box-shadow: var(--shadow-card);
    animation: slideInRight 0.2s ease;
  `;
  toast.textContent = message;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 2500);
}

// ── Confirm modal ────────────────────────────────────────────
function confirmAction(message, onConfirm) {
  const overlay = document.createElement('div');
  overlay.style.cssText = `
    position: fixed; inset: 0; z-index: 9998;
    background: rgba(0,0,0,0.6); display: flex;
    align-items: center; justify-content: center;
  `;

  const modal = document.createElement('div');
  modal.style.cssText = `
    background: var(--surface); border: 1px solid var(--border);
    border-radius: var(--r-lg); padding: var(--sp-lg);
    width: 360px; box-shadow: var(--shadow-card);
  `;
  modal.innerHTML = `
    <p style="font-size:14px;margin-bottom:var(--sp-lg);color:var(--text-primary)">${message}</p>
    <div style="display:flex;gap:var(--sp-sm);justify-content:flex-end">
      <button class="btn btn-outline btn-sm" id="confirmCancel">Cancel</button>
      <button class="btn btn-danger btn-sm" id="confirmOk">Delete</button>
    </div>
  `;

  overlay.appendChild(modal);
  document.body.appendChild(overlay);

  modal.querySelector('#confirmCancel').onclick = () => overlay.remove();
  modal.querySelector('#confirmOk').onclick = () => {
    overlay.remove();
    onConfirm();
  };
}

// ── HTMX event hooks ─────────────────────────────────────────
document.addEventListener('htmx:afterRequest', (e) => {
  if (e.detail.failed) {
    showToast('Request failed — check if the API server is running', 'error');
  }
});

document.addEventListener('htmx:responseError', () => {
  showToast('API error — see browser console for details', 'error');
});

// ── CSS animation for toast ──────────────────────────────────
const style = document.createElement('style');
style.textContent = `
  @keyframes slideInRight {
    from { opacity: 0; transform: translateX(16px); }
    to   { opacity: 1; transform: translateX(0); }
  }
`;
document.head.appendChild(style);
