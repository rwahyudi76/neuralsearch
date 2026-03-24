/**
 * Sidebar WebviewView — the main search panel rendered in the VS Code sidebar.
 */
import * as vscode from 'vscode';
import * as path   from 'path';
import * as fs     from 'fs';
import { NeuralSearchClient } from './apiClient';
import { navigateToResult }   from './navigation';

export class SearchSidebarProvider implements vscode.WebviewViewProvider {
  private view?: vscode.WebviewView;

  constructor(
    private readonly ctx:    vscode.ExtensionContext,
    private readonly client: NeuralSearchClient,
  ) {}

  resolveWebviewView(
    view:           vscode.WebviewView,
    _context:       vscode.WebviewViewResolveContext,
    _token:         vscode.CancellationToken,
  ): void {
    this.view = view;
    view.webview.options = {
      enableScripts:      true,
      localResourceRoots: [vscode.Uri.joinPath(this.ctx.extensionUri, 'out', 'webview')],
    };
    view.webview.html = this.getHtml(view.webview);

    // Handle messages from webview
    view.webview.onDidReceiveMessage(async (msg) => {
      switch (msg.type) {
        case 'search':
          await this.handleSearch(msg.query, msg.language);
          break;
        case 'navigate':
          await navigateToResult(msg.result);
          break;
        case 'index':
          await this.handleIndex();
          break;
      }
    }, undefined, this.ctx.subscriptions);
  }

  private async handleSearch(query: string, language?: string): Promise<void> {
    if (!query?.trim()) { return; }
    this.postMessage({ type: 'loading' });
    try {
      const resp = await this.client.search(query, language || undefined);
      this.postMessage({ type: 'results', ...resp });
    } catch (err) {
      this.postMessage({ type: 'error', message: String(err) });
    }
  }

  private async handleIndex(): Promise<void> {
    const folder = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
    if (!folder) {
      this.postMessage({ type: 'error', message: 'No workspace folder open' });
      return;
    }
    const job = await this.client.triggerIndex(folder, folder);
    this.postMessage({ type: 'indexStarted', jobId: job.job_id });
  }

  private postMessage(msg: object): void {
    this.view?.webview.postMessage(msg);
  }

  private getHtml(webview: vscode.Webview): string {
    // Load from compiled webview or inline template
    const tmplPath = path.join(this.ctx.extensionPath, 'out', 'webview', 'panel.html');
    if (fs.existsSync(tmplPath)) {
      return fs.readFileSync(tmplPath, 'utf-8');
    }
    return this.inlineHtml(webview);
  }

  private inlineHtml(_webview: vscode.Webview): string {
    return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline';">
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: var(--vscode-font-family);
      font-size:   var(--vscode-font-size);
      color:       var(--vscode-foreground);
      background:  var(--vscode-sideBar-background);
      padding: 8px;
    }
    .search-input {
      width: 100%;
      padding: 6px 10px;
      border: 1px solid var(--vscode-input-border);
      background: var(--vscode-input-background);
      color: var(--vscode-input-foreground);
      border-radius: 4px;
      font-size: 13px;
      outline: none;
      margin-bottom: 6px;
    }
    .search-input:focus { border-color: var(--vscode-focusBorder); }
    select {
      width: 100%;
      padding: 5px 8px;
      background: var(--vscode-dropdown-background);
      color: var(--vscode-dropdown-foreground);
      border: 1px solid var(--vscode-dropdown-border);
      border-radius: 4px;
      font-size: 12px;
      margin-bottom: 8px;
    }
    .result-item {
      padding: 8px;
      border: 1px solid var(--vscode-panel-border, #444);
      border-radius: 4px;
      margin-bottom: 6px;
      cursor: pointer;
    }
    .result-item:hover { background: var(--vscode-list-hoverBackground); }
    .result-fn { font-weight: 600; font-size: 13px; margin-bottom: 2px; font-family: var(--vscode-editor-font-family); color: var(--vscode-symbolIcon-functionForeground, #7B6AF7); }
    .result-path { font-size: 11px; color: var(--vscode-descriptionForeground); font-family: var(--vscode-editor-font-family); }
    .result-snippet { font-family: var(--vscode-editor-font-family); font-size: 11px; color: var(--vscode-descriptionForeground); margin-top: 4px; white-space: pre-wrap; overflow: hidden; max-height: 48px; }
    .result-score { font-size: 10px; color: var(--vscode-descriptionForeground); float: right; }
    .status { font-size: 12px; color: var(--vscode-descriptionForeground); padding: 8px; }
    .btn { width:100%; padding:6px; background:var(--vscode-button-background); color:var(--vscode-button-foreground); border:none; border-radius:4px; cursor:pointer; font-size:12px; margin-bottom:6px; }
    .btn:hover { background: var(--vscode-button-hoverBackground); }
  </style>
</head>
<body>
  <input id="q" class="search-input" type="text" placeholder="Semantic search..." autocomplete="off" />
  <select id="lang">
    <option value="">All Languages</option>
    <option value="go">Go</option>
    <option value="python">Python</option>
    <option value="typescript">TypeScript</option>
    <option value="javascript">JavaScript</option>
    <option value="rust">Rust</option>
    <option value="java">Java</option>
  </select>
  <div id="results"><div class="status">Type to search your codebase</div></div>
  <button class="btn" id="indexBtn">⚡ Index This Workspace</button>

  <script>
    const vscode = acquireVsCodeApi();
    const q      = document.getElementById('q');
    const lang   = document.getElementById('lang');
    const res    = document.getElementById('results');
    let timer;

    q.addEventListener('input', () => {
      clearTimeout(timer);
      if (!q.value.trim()) { res.innerHTML = '<div class="status">Type to search</div>'; return; }
      timer = setTimeout(() => {
        vscode.postMessage({ type: 'search', query: q.value, language: lang.value });
      }, 350);
    });

    lang.addEventListener('change', () => {
      if (q.value.trim()) vscode.postMessage({ type: 'search', query: q.value, language: lang.value });
    });

    document.getElementById('indexBtn').addEventListener('click', () => {
      vscode.postMessage({ type: 'index' });
    });

    window.addEventListener('message', (e) => {
      const msg = e.data;
      if (msg.type === 'loading') {
        res.innerHTML = '<div class="status">Searching...</div>';
      } else if (msg.type === 'results') {
        if (!msg.results.length) {
          res.innerHTML = '<div class="status">No results found</div>';
          return;
        }
        res.innerHTML = msg.results.map(r => \`
          <div class="result-item" onclick="navigate(\${JSON.stringify(r).replace(/'/g,'&apos;')})">
            <span class="result-score">\${(r.score * 100).toFixed(0)}%</span>
            <div class="result-fn">\${r.function_name}</div>
            <div class="result-path">\${r.file_path}:\${r.start_line}</div>
            <div class="result-snippet">\${r.snippet.slice(0,200)}</div>
          </div>
        \`).join('');
      } else if (msg.type === 'error') {
        res.innerHTML = '<div class="status">⚠ ' + msg.message + '</div>';
      } else if (msg.type === 'indexStarted') {
        res.innerHTML = '<div class="status">⚡ Indexing started — job: ' + msg.jobId + '</div>';
      }
    });

    function navigate(result) {
      vscode.postMessage({ type: 'navigate', result });
    }
  </script>
</body>
</html>`;
  }
}
