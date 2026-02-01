import { useState, useEffect, useRef, FormEvent } from 'react';
import { Note, ConnectionStatus } from './types';
import { NotesService } from './services/NotesService';
import './App.css';

function App() {
  const [notes, setNotes] = useState<Note[]>([]);
  const [noteText, setNoteText] = useState('');
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>('disconnected');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const notesServiceRef = useRef<NotesService | null>(null);
  const seenVersions = useRef<Set<number>>(new Set());

  useEffect(() => {
    const notesService = new NotesService({
      onNote: (note: Note) => {
        // Deduplication: only add if we haven't seen this version
        if (!seenVersions.current.has(note.version)) {
          seenVersions.current.add(note.version);
          setNotes(prev => {
            // Add new note and sort by version descending (newest first)
            const updated = [...prev, note];
            return updated.sort((a, b) => b.version - a.version);
          });
        }
      },
      onConnectionChange: (status: ConnectionStatus) => {
        setConnectionStatus(status);
      }
    });

    notesServiceRef.current = notesService;
    notesService.connect();

    return () => {
      notesService.disconnect();
    };
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();

    if (!noteText.trim()) {
      return;
    }

    setIsSubmitting(true);
    setError(null);

    try {
      await notesServiceRef.current?.createNote(noteText.trim());
      setNoteText('');
      setIsModalOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create note');
    } finally {
      setIsSubmitting(false);
    }
  };

  const getStatusColor = () => {
    switch (connectionStatus) {
      case 'connected-ws':
        return '#4ade80';
      case 'connected-sse':
        return '#fbbf24';
      case 'connecting':
        return '#60a5fa';
      default:
        return '#ef4444';
    }
  };

  const getStatusText = () => {
    switch (connectionStatus) {
      case 'connected-ws':
        return 'Connected (WebSocket)';
      case 'connected-sse':
        return 'Connected (SSE)';
      case 'connecting':
        return 'Connecting...';
      default:
        return 'Disconnected';
    }
  };

  return (
    <div className="app">
      <header className="header">
        <h1>My Notes</h1>
        <div className="status" style={{ backgroundColor: getStatusColor() }}>
          {getStatusText()}
        </div>
      </header>

      <main className="main">
        <div className="notes-container">
          <div className="notes-header">
            <h2>All Notes</h2>
            <span className="notes-count">{notes.length} {notes.length === 1 ? 'note' : 'notes'}</span>
          </div>
          <div className="notes-list">
            {notes.length === 0 ? (
              <div className="empty-state">
                <div className="empty-icon">📝</div>
                <p>No notes yet</p>
                <span>Click the + button to create your first note</span>
              </div>
            ) : (
              notes.map((note) => (
                <div key={note.version} className="note-item">
                  <div className="note-content">
                    <div className="note-text">{note.text}</div>
                    <div className="note-footer">
                      <span className="note-version">v{note.version}</span>
                      <span className="note-time">
                        {new Date(note.created_at).toLocaleString()}
                      </span>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Floating Action Button */}
        <button
          className="fab"
          onClick={() => setIsModalOpen(true)}
          aria-label="Add new note"
        >
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
            <path d="M12 5V19M5 12H19" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"/>
          </svg>
        </button>

        {/* Modal */}
        {isModalOpen && (
          <div className="modal-overlay" onClick={() => setIsModalOpen(false)}>
            <div className="modal" onClick={(e) => e.stopPropagation()}>
              <div className="modal-header">
                <h3>Create New Note</h3>
                <button
                  className="modal-close"
                  onClick={() => setIsModalOpen(false)}
                  aria-label="Close"
                >
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
                    <path d="M18 6L6 18M6 6L18 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                  </svg>
                </button>
              </div>

              {error && (
                <div className="error">
                  {error}
                </div>
              )}

              <form onSubmit={handleSubmit} className="modal-form">
                <textarea
                  value={noteText}
                  onChange={(e) => setNoteText(e.target.value)}
                  placeholder="What's on your mind?"
                  disabled={isSubmitting}
                  className="modal-textarea"
                  maxLength={500}
                  rows={4}
                  autoFocus
                />
                <div className="modal-actions">
                  <button
                    type="button"
                    onClick={() => setIsModalOpen(false)}
                    className="btn-cancel"
                    disabled={isSubmitting}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isSubmitting || !noteText.trim()}
                    className="btn-submit"
                  >
                    {isSubmitting ? 'Creating...' : 'Create Note'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
