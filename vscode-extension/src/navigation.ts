/**
 * Navigate to a search result: open file and scroll to the matched function,
 * then highlight the range and fade it after 3 seconds.
 */
import * as vscode from 'vscode';
import { SearchResult }  from './apiClient';

// Decoration type — purple left-border + faint background highlight
const MATCH_DECORATION = vscode.window.createTextEditorDecorationType({
  backgroundColor: 'rgba(123, 106, 247, 0.12)',
  borderLeft:      '2px solid rgba(123, 106, 247, 0.8)',
  isWholeLine:     true,
});

export async function navigateToResult(result: SearchResult): Promise<void> {
  const uri  = vscode.Uri.file(result.file_path);
  const line = Math.max(0, result.start_line - 1);   // 0-indexed
  const end  = Math.max(line, result.end_line - 1);

  let doc: vscode.TextDocument;
  try {
    doc = await vscode.workspace.openTextDocument(uri);
  } catch {
    vscode.window.showErrorMessage(`[NeuralSearch] Cannot open: ${result.file_path}`);
    return;
  }

  const editor = await vscode.window.showTextDocument(doc, {
    preview:     false,
    selection:   new vscode.Range(line, 0, line, 0),
    viewColumn:  vscode.ViewColumn.One,
  });

  // Reveal the function in the editor
  const revealRange = new vscode.Range(
    new vscode.Position(line, 0),
    new vscode.Position(Math.min(end, doc.lineCount - 1), 0),
  );
  editor.revealRange(revealRange, vscode.TextEditorRevealType.InCenterIfOutsideViewport);

  // Apply match highlight decoration
  const decorationRange = new vscode.Range(
    new vscode.Position(line, 0),
    new vscode.Position(Math.min(end, doc.lineCount - 1), Number.MAX_SAFE_INTEGER),
  );
  editor.setDecorations(MATCH_DECORATION, [decorationRange]);

  // Fade highlight after 3 seconds
  setTimeout(() => {
    editor.setDecorations(MATCH_DECORATION, []);
  }, 3000);
}
