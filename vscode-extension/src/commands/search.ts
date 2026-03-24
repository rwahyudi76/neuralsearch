/**
 * Inline semantic search command — opens a QuickPick with debounced API calls.
 * Triggered by Cmd+Shift+F.
 */
import * as vscode from 'vscode';
import { NeuralSearchClient, SearchResult } from '../apiClient';
import { navigateToResult }                 from '../navigation';

export async function semanticSearchCommand(client: NeuralSearchClient): Promise<void> {
  const config   = vscode.workspace.getConfiguration('neuralsearch');
  const maxRes   = config.get<number>('maxResults', 10);
  const langs    = config.get<string[]>('languages', []);

  const qp = vscode.window.createQuickPick<SearchQuickPickItem>();
  qp.placeholder   = 'Semantic search your codebase... e.g. "find JWT validation logic"';
  qp.matchOnDetail = true;
  qp.busy          = false;

  let debounceTimer: ReturnType<typeof setTimeout> | undefined;

  qp.onDidChangeValue(async (value) => {
    if (!value.trim()) {
      qp.items = [];
      qp.busy  = false;
      return;
    }

    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(async () => {
      qp.busy = true;
      try {
        const resp = await client.search(value, undefined, undefined, maxRes);
        qp.items = resp.results.map((r) => resultToQuickPickItem(r));
      } catch (err) {
        qp.items = [{
          label:       '$(error) Search failed',
          description: String(err),
          result:      null,
        }];
      } finally {
        qp.busy = false;
      }
    }, 400);
  });

  qp.onDidAccept(async () => {
    const selected = qp.selectedItems[0];
    if (!selected?.result) { return; }
    qp.hide();
    await navigateToResult(selected.result);
  });

  qp.onDidHide(() => {
    clearTimeout(debounceTimer);
    qp.dispose();
  });

  qp.show();
}

interface SearchQuickPickItem extends vscode.QuickPickItem {
  result: SearchResult | null;
}

function resultToQuickPickItem(r: SearchResult): SearchQuickPickItem {
  const langIcon = langEmoji(r.language);
  return {
    label:       `${langIcon} ${r.function_name}`,
    description: `${r.file_path}:${r.start_line}`,
    detail:      r.snippet.split('\n').slice(0, 2).join(' ').trim(),
    result:      r,
  };
}

function langEmoji(lang: string): string {
  const map: Record<string, string> = {
    go:         '🔵',
    python:     '🐍',
    javascript: '🟨',
    typescript: '🔷',
    rust:       '🦀',
    java:       '☕',
  };
  return map[lang] || '📄';
}
