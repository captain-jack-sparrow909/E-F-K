export interface Note {
  id: number;
  text: string;
  version: number;
  created_at: string;
}

export type ConnectionStatus = 'disconnected' | 'connecting' | 'connected-ws' | 'connected-sse';

export interface NotesServiceCallbacks {
  onNote: (note: Note) => void;
  onConnectionChange: (status: ConnectionStatus) => void;
}
