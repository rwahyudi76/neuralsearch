/**
 * Status bar item showing current index state.
 * States: Indexed ✓ | Indexing N% | Not Indexed | Error ✗
 */
import * as vscode from 'vscode';
import { NeuralSearchClient } from './apiClient';

type IndexState = 'indexed' | 'indexing' | 'not-indexed' | 'error';

interface StateConfig {
  text:    string;
  tooltip: string;
  color?:  vscode.ThemeColor;
  bg?:     vscode.ThemeColor;
}

const STATE_MAP: Record<IndexState, StateConfig> = {
  'indexed':     { text: '$(check) NeuralSearch', tooltip: 'Workspace indexed — click to search',     color: new vscode.ThemeColor('charts.green')  },
  'indexing':    { text: '$(sync~spin) Indexing', tooltip: 'Indexing in progress...',                 color: new vscode.ThemeColor('charts.yellow') },
  'not-indexed': { text: '$(circle-slash) Not Indexed', tooltip: 'Workspace not indexed — click to index', color: new vscode.ThemeColor('charts.gray') },
  'error':       { text: '$(error) NeuralSearch', tooltip: 'Index error — click for details',          color: new vscode.ThemeColor('charts.red')    },
};

export class StatusBarManager {
  private item:   vscode.StatusBarItem;
  private state:  IndexState = 'not-indexed';
  private client: NeuralSearchClient;
  private timer?: ReturnType<typeof setInterval>;

  constructor(ctx: vscode.ExtensionContext, client: NeuralSearchClient) {
    this.client = client;
    this.item = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
    this.item.command = 'neuralsearch.sidebarSearch.focus';
    ctx.subscriptions.push(this.item);
  }

  start(): void {
    this.render();
    this.item.show();
    // Poll health every 30s
    this.timer = setInterval(() => this.checkHealth(), 30_000);
    this.checkHealth();
  }

  private async checkHealth(): Promise<void> {
    const ok = await this.client.healthCheck();
    this.setState(ok ? 'indexed' : 'error');
  }

  setState(state: IndexState, extra?: string): void {
    this.state = state;
    this.render(extra);
  }

  setIndexingProgress(percent: number, file?: string): void {
    this.state = 'indexing';
    const cfg = STATE_MAP['indexing'];
    this.item.text    = `$(sync~spin) Indexing ${percent}%`;
    this.item.tooltip = file ? `Indexing: ${file}` : cfg.tooltip;
    this.item.color   = cfg.color;
  }

  private render(extra?: string): void {
    const cfg = STATE_MAP[this.state];
    this.item.text    = cfg.text;
    this.item.tooltip = extra || cfg.tooltip;
    this.item.color   = cfg.color;
  }

  dispose(): void {
    clearInterval(this.timer);
    this.item.dispose();
  }
}
