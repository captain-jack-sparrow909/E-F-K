import { Note, NotesServiceCallbacks, ConnectionStatus } from '../types';

const WS_TIMEOUT = 5000; // 5 seconds before fallback to SSE
const RECONNECT_DELAY_BASE = 1000; // Base delay for exponential backoff
const MAX_RECONNECT_DELAY = 30000; // Max 30 seconds between reconnect attempts

export class NotesService {
  private callbacks: NotesServiceCallbacks;
  private ws: WebSocket | null = null;
  private eventSource: EventSource | null = null;
  private reconnectAttempts = 0;
  private reconnectTimeout: ReturnType<typeof setTimeout> | null = null;
  private wsTimeoutId: ReturnType<typeof setTimeout> | null = null;
  private currentStatus: ConnectionStatus = 'disconnected';
  private useSSE = false; // Start with WebSocket

  constructor(callbacks: NotesServiceCallbacks) {
    this.callbacks = callbacks;
  }

  private setStatus(status: ConnectionStatus) {
    if (this.currentStatus !== status) {
      this.currentStatus = status;
      this.callbacks.onConnectionChange(status);
    }
  }

  private getLastSeenVersion(): number {
    const stored = localStorage.getItem('lastSeenVersion');
    return stored ? parseInt(stored, 10) : 0;
  }

  private setLastSeenVersion(version: number) {
    localStorage.setItem('lastSeenVersion', version.toString());
  }

  async connect() {
    this.setStatus('connecting');

    // Catch up on missed notes first
    await this.catchUp();

    // Try WebSocket first unless we've explicitly fallen back to SSE
    if (!this.useSSE) {
      this.connectWebSocket();
    } else {
      this.connectSSE();
    }
  }

  private async catchUp() {
    try {
      const lastVersion = this.getLastSeenVersion();
      const response = await fetch(`/api/notes?since_version=${lastVersion}&limit=1000`);

      if (response.ok) {
        const data = await response.json();
        const notes: Note[] = data.notes || [];

        notes.forEach(note => {
          if (note.version > lastVersion) {
            this.callbacks.onNote(note);
            this.setLastSeenVersion(note.version);
          }
        });
      }
    } catch (error) {
      console.error('Failed to catch up:', error);
    }
  }

  private connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/api/ws`;

    this.ws = new WebSocket(wsUrl);

    // Set timeout to fallback to SSE if WS doesn't connect
    this.wsTimeoutId = setTimeout(() => {
      if (this.currentStatus !== 'connected-ws') {
        console.warn('WebSocket connection timeout, falling back to SSE');
        this.fallbackToSSE();
      }
    }, WS_TIMEOUT);

    this.ws.onopen = () => {
      if (this.wsTimeoutId) {
        clearTimeout(this.wsTimeoutId);
        this.wsTimeoutId = null;
      }
      console.log('WebSocket connected');
      this.setStatus('connected-ws');
      this.reconnectAttempts = 0;
    };

    this.ws.onmessage = (event) => {
      try {
        const note: Note = JSON.parse(event.data);
        const lastVersion = this.getLastSeenVersion();

        if (note.version > lastVersion) {
          this.callbacks.onNote(note);
          this.setLastSeenVersion(note.version);
        }
      } catch (error) {
        console.error('Failed to parse WebSocket message:', error);
      }
    };

    this.ws.onerror = (error) => {
      console.error('WebSocket error:', error);
      this.fallbackToSSE();
    };

    this.ws.onclose = () => {
      console.log('WebSocket closed');
      this.setStatus('disconnected');
      this.scheduleReconnect();
    };
  }

  private connectSSE() {
    this.useSSE = true;
    const sseUrl = `/api/stream`;

    this.eventSource = new EventSource(sseUrl);

    this.eventSource.onopen = () => {
      console.log('SSE connected');
      this.setStatus('connected-sse');
      this.reconnectAttempts = 0;
    };

    this.eventSource.onmessage = (event) => {
      try {
        const note: Note = JSON.parse(event.data);
        const lastVersion = this.getLastSeenVersion();

        if (note.version > lastVersion) {
          this.callbacks.onNote(note);
          this.setLastSeenVersion(note.version);
        }
      } catch (error) {
        console.error('Failed to parse SSE message:', error);
      }
    };

    this.eventSource.onerror = (error) => {
      console.error('SSE error:', error);
      this.setStatus('disconnected');
      this.scheduleReconnect();
    };
  }

  private fallbackToSSE() {
    if (this.wsTimeoutId) {
      clearTimeout(this.wsTimeoutId);
      this.wsTimeoutId = null;
    }

    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }

    console.log('Falling back to SSE');
    this.connectSSE();
  }

  private scheduleReconnect() {
    if (this.reconnectTimeout) {
      clearTimeout(this.reconnectTimeout);
    }

    const delay = Math.min(
      RECONNECT_DELAY_BASE * Math.pow(2, this.reconnectAttempts),
      MAX_RECONNECT_DELAY
    );

    this.reconnectAttempts++;

    console.log(`Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts})`);

    this.reconnectTimeout = setTimeout(() => {
      this.connect();
    }, delay);
  }

  disconnect() {
    if (this.reconnectTimeout) {
      clearTimeout(this.reconnectTimeout);
      this.reconnectTimeout = null;
    }

    if (this.wsTimeoutId) {
      clearTimeout(this.wsTimeoutId);
      this.wsTimeoutId = null;
    }

    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }

    if (this.eventSource) {
      this.eventSource.close();
      this.eventSource = null;
    }

    this.setStatus('disconnected');
  }

  async createNote(text: string): Promise<void> {
    const idempotencyKey = crypto.randomUUID();
    const maxRetries = 3;
    let attempt = 0;

    while (attempt < maxRetries) {
      try {
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 10000); // 10s timeout

        const response = await fetch('/api/notes', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Idempotency-Key': idempotencyKey
          },
          body: JSON.stringify({ text }),
          signal: controller.signal
        });

        clearTimeout(timeoutId);

        if (response.status === 429) {
          const retryAfter = response.headers.get('Retry-After');
          throw new Error(`Rate limited. Retry after ${retryAfter} seconds`);
        }

        if (!response.ok) {
          const errorData = await response.json();
          throw new Error(errorData.detail || 'Failed to create note');
        }

        return; // Success
      } catch (error) {
        attempt++;

        if (attempt >= maxRetries) {
          throw error;
        }

        // Exponential backoff
        const delay = RECONNECT_DELAY_BASE * Math.pow(2, attempt - 1);
        console.log(`Retry ${attempt}/${maxRetries} in ${delay}ms`);
        await new Promise(resolve => setTimeout(resolve, delay));
      }
    }
  }
}
