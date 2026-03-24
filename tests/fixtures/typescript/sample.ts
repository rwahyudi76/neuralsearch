/**
 * TypeScript sample fixture for NeuralSearch testing.
 */

export interface SearchResult {
  id: string;
  filePath: string;
  language: string;
  functionName: string;
  snippet: string;
  startLine: number;
  endLine: number;
  score: number;
}

export interface SearchResponse {
  results: SearchResult[];
  query: string;
  total: number;
  durationMs: number;
}

/** Debounce a function call by `delay` milliseconds. */
export function debounce<T extends (...args: unknown[]) => void>(
  fn: T,
  delay: number
): (...args: Parameters<T>) => void {
  let timer: ReturnType<typeof setTimeout> | undefined;
  return function (...args: Parameters<T>) {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

/** Generate a SHA-256 hex digest of a string using the Web Crypto API. */
export async function sha256Hex(input: string): Promise<string> {
  const encoded = new TextEncoder().encode(input);
  const hashBuf = await crypto.subtle.digest('SHA-256', encoded);
  const hashArr = Array.from(new Uint8Array(hashBuf));
  return hashArr.map(b => b.toString(16).padStart(2, '0')).join('');
}

/** Navigate to a search result in the VS Code extension. */
export async function navigateToSearchResult(
  result: SearchResult,
  openDocument: (path: string) => Promise<unknown>,
  revealLine: (doc: unknown, line: number) => void
): Promise<void> {
  if (!result.filePath) {
    throw new Error('Search result has no file path');
  }
  const doc = await openDocument(result.filePath);
  revealLine(doc, Math.max(0, result.startLine - 1));
}

/** Format a search result for display in a QuickPick item. */
export function formatQuickPickLabel(result: SearchResult): string {
  const langEmoji: Record<string, string> = {
    go: '🔵',
    python: '🐍',
    javascript: '🟨',
    typescript: '🔷',
    rust: '🦀',
    java: '☕',
  };
  const icon = langEmoji[result.language] ?? '📄';
  return `${icon} ${result.functionName}`;
}

/** A simple LRU cache for search results. */
export class LRUCache<K, V> {
  private readonly map = new Map<K, V>();

  constructor(private readonly maxSize: number) {}

  get(key: K): V | undefined {
    if (!this.map.has(key)) return undefined;
    const val = this.map.get(key)!;
    this.map.delete(key);
    this.map.set(key, val);
    return val;
  }

  set(key: K, value: V): void {
    if (this.map.has(key)) this.map.delete(key);
    else if (this.map.size >= this.maxSize) {
      this.map.delete(this.map.keys().next().value);
    }
    this.map.set(key, value);
  }

  get size(): number {
    return this.map.size;
  }
}
