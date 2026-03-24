/**
 * NeuralSearch API client — typed HTTP client for the Go API server.
 * Works entirely offline (no internet needed).
 */

export interface SearchResult {
  id:            string;
  score:         number;
  file_path:     string;
  start_line:    number;
  end_line:      number;
  function_name: string;
  language:      string;
  snippet:       string;
  workspace:     string;
}

export interface SearchResponse {
  results:    SearchResult[];
  elapsed_ms: number;
  count:      number;
}

export interface IndexJob {
  job_id:  string;
  status:  string;
}

export interface IndexStatus {
  status:       string;
  total:        number;
  indexed:      number;
  current_file: string;
  started_at:   number;
  duration?:    number;
}

export class NeuralSearchClient {
  private serverUrl: string;
  private apiKey:    string;

  constructor(serverUrl: string, apiKey: string) {
    this.serverUrl = serverUrl.replace(/\/$/, '');
    this.apiKey    = apiKey;
  }

  updateConfig(serverUrl: string, apiKey: string): void {
    this.serverUrl = serverUrl.replace(/\/$/, '');
    this.apiKey    = apiKey;
  }

  private headers(): Record<string, string> {
    const h: Record<string, string> = { 'Content-Type': 'application/json' };
    if (this.apiKey) {
      h['Authorization'] = `Bearer ${this.apiKey}`;
    }
    return h;
  }

  async search(
    query:     string,
    language?: string,
    workspace?: string,
    limit = 10,
  ): Promise<SearchResponse> {
    const res = await fetch(`${this.serverUrl}/api/v1/search`, {
      method:  'POST',
      headers: this.headers(),
      body:    JSON.stringify({ query, language: language || null, workspace: workspace || null, limit }),
    });
    if (!res.ok) {
      throw new Error(`Search failed: ${res.status} ${res.statusText}`);
    }
    return res.json() as Promise<SearchResponse>;
  }

  async triggerIndex(path: string, workspace: string, force = false): Promise<IndexJob> {
    const res = await fetch(`${this.serverUrl}/api/v1/index`, {
      method:  'POST',
      headers: this.headers(),
      body:    JSON.stringify({ path, workspace, force }),
    });
    if (!res.ok) {
      throw new Error(`Index trigger failed: ${res.status}`);
    }
    return res.json() as Promise<IndexJob>;
  }

  async getIndexStatus(jobId: string): Promise<IndexStatus> {
    const res = await fetch(`${this.serverUrl}/api/v1/index/status?job_id=${encodeURIComponent(jobId)}`, {
      headers: this.headers(),
    });
    if (!res.ok) {
      throw new Error(`Status check failed: ${res.status}`);
    }
    return res.json() as Promise<IndexStatus>;
  }

  async healthCheck(): Promise<boolean> {
    try {
      const res = await fetch(`${this.serverUrl}/api/v1/health`, {
        headers: this.headers(),
        signal:  AbortSignal.timeout(3000),
      });
      return res.ok;
    } catch {
      return false;
    }
  }

  openIndexStream(jobId: string): WebSocket {
    const wsUrl = this.serverUrl.replace(/^http/, 'ws');
    return new WebSocket(`${wsUrl}/api/v1/index/stream?job_id=${encodeURIComponent(jobId)}`);
  }
}
