/**
 * NeuralSearch VSCode Extension — Entry Point
 * Registers commands, sidebar webview, and status bar.
 */
import * as vscode from 'vscode';
import { SearchSidebarProvider } from './searchPanel';
import { StatusBarManager }      from './statusBar';
import { semanticSearchCommand } from './commands/search';
import { NeuralSearchClient }    from './apiClient';

export function activate(context: vscode.ExtensionContext): void {
  console.log('[NeuralSearch] Extension activated');

  const config  = vscode.workspace.getConfiguration('neuralsearch');
  const client  = new NeuralSearchClient(
    config.get<string>('serverUrl', 'http://localhost:8090'),
    config.get<string>('apiKey',    ''),
  );

  // Status bar
  const statusBar = new StatusBarManager(context, client);
  statusBar.start();

  // Sidebar search panel
  const sidebarProvider = new SearchSidebarProvider(context, client);
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider(
      'neuralsearch.sidebarSearch',
      sidebarProvider,
      { webviewOptions: { retainContextWhenHidden: true } },
    ),
  );

  // Commands
  context.subscriptions.push(
    vscode.commands.registerCommand(
      'neuralsearch.semanticSearch',
      () => semanticSearchCommand(client),
    ),
    vscode.commands.registerCommand(
      'neuralsearch.indexWorkspace',
      async () => {
        const folder = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
        if (!folder) {
          vscode.window.showWarningMessage('No workspace folder open');
          return;
        }
        const job = await client.triggerIndex(folder, folder);
        vscode.window.showInformationMessage(
          `[NeuralSearch] Indexing started — job: ${job.job_id}`,
        );
      },
    ),
    vscode.commands.registerCommand(
      'neuralsearch.openSettings',
      () => vscode.commands.executeCommand('workbench.action.openSettings', 'neuralsearch'),
    ),
  );

  // Listen for config changes
  context.subscriptions.push(
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration('neuralsearch')) {
        const updated = vscode.workspace.getConfiguration('neuralsearch');
        client.updateConfig(
          updated.get<string>('serverUrl', 'http://localhost:8090'),
          updated.get<string>('apiKey',    ''),
        );
      }
    }),
  );
}

export function deactivate(): void {
  console.log('[NeuralSearch] Extension deactivated');
}
