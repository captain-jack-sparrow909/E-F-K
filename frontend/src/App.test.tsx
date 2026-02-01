import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';
import { NotesService } from './services/NotesService';
import { Note, ConnectionStatus } from './types';

// Mock NotesService
vi.mock('./services/NotesService');

describe('App Component', () => {
  let mockNotesService: any;
  let onNoteCallback: ((note: Note) => void) | null = null;
  let onConnectionChangeCallback: ((status: ConnectionStatus) => void) | null = null;

  beforeEach(() => {
    // Clear all mocks before each test
    vi.clearAllMocks();

    // Mock NotesService implementation
    mockNotesService = {
      connect: vi.fn(),
      disconnect: vi.fn(),
      createNote: vi.fn(),
    };

    (NotesService as any).mockImplementation((callbacks: any) => {
      onNoteCallback = callbacks.onNote;
      onConnectionChangeCallback = callbacks.onConnectionChange;
      return mockNotesService;
    });

    // Clear localStorage
    localStorage.clear();
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  describe('Initialization', () => {
    it('should render the App component', () => {
      render(<App />);
      expect(screen.getByText('My Notes')).toBeInTheDocument();
    });

    it('should initialize NotesService with callbacks on mount', () => {
      render(<App />);
      expect(NotesService).toHaveBeenCalled();
      expect(mockNotesService.connect).toHaveBeenCalled();
    });

    it('should disconnect NotesService on unmount', () => {
      const { unmount } = render(<App />);
      unmount();
      expect(mockNotesService.disconnect).toHaveBeenCalled();
    });

    it('should display initial disconnected status', () => {
      render(<App />);
      expect(screen.getByText('Disconnected')).toBeInTheDocument();
    });
  });

  describe('Connection Status', () => {
    it('should display "Connecting..." status', () => {
      render(<App />);
      onConnectionChangeCallback?.('connecting');
      expect(screen.getByText('Connecting...')).toBeInTheDocument();
    });

    it('should display "Connected (WebSocket)" status', () => {
      render(<App />);
      onConnectionChangeCallback?.('connected-ws');
      expect(screen.getByText('Connected (WebSocket)')).toBeInTheDocument();
    });

    it('should display "Connected (SSE)" status', () => {
      render(<App />);
      onConnectionChangeCallback?.('connected-sse');
      expect(screen.getByText('Connected (SSE)')).toBeInTheDocument();
    });

    it('should update status color based on connection state', () => {
      render(<App />);
      const statusDiv = screen.getByText('Disconnected').closest('.status');

      onConnectionChangeCallback?.('connected-ws');
      expect(statusDiv).toHaveStyle({ backgroundColor: '#4ade80' });

      onConnectionChangeCallback?.('connected-sse');
      expect(statusDiv).toHaveStyle({ backgroundColor: '#fbbf24' });

      onConnectionChangeCallback?.('connecting');
      expect(statusDiv).toHaveStyle({ backgroundColor: '#60a5fa' });

      onConnectionChangeCallback?.('disconnected');
      expect(statusDiv).toHaveStyle({ backgroundColor: '#ef4444' });
    });
  });

  describe('Notes Display', () => {
    it('should display empty state when no notes exist', () => {
      render(<App />);
      expect(screen.getByText('No notes yet')).toBeInTheDocument();
      expect(screen.getByText('Click the + button to create your first note')).toBeInTheDocument();
    });

    it('should display note count as 0 initially', () => {
      render(<App />);
      expect(screen.getByText('0 notes')).toBeInTheDocument();
    });

    it('should add a note when onNote callback is called', async () => {
      render(<App />);

      const testNote: Note = {
        id: 1,
        text: 'Test note',
        version: 1,
        created_at: '2026-02-01T12:00:00Z',
      };

      onNoteCallback?.(testNote);

      await waitFor(() => {
        expect(screen.getByText('Test note')).toBeInTheDocument();
      });
    });

    it('should display correct note count after adding notes', async () => {
      render(<App />);

      const note1: Note = {
        id: 1,
        text: 'First note',
        version: 1,
        created_at: '2026-02-01T12:00:00Z',
      };

      const note2: Note = {
        id: 2,
        text: 'Second note',
        version: 2,
        created_at: '2026-02-01T12:01:00Z',
      };

      onNoteCallback?.(note1);
      onNoteCallback?.(note2);

      await waitFor(() => {
        expect(screen.getByText('2 notes')).toBeInTheDocument();
      });
    });

    it('should display notes sorted by version descending', async () => {
      render(<App />);

      const note1: Note = {
        id: 1,
        text: 'First note',
        version: 1,
        created_at: '2026-02-01T12:00:00Z',
      };

      const note2: Note = {
        id: 2,
        text: 'Second note',
        version: 2,
        created_at: '2026-02-01T12:01:00Z',
      };

      onNoteCallback?.(note1);
      onNoteCallback?.(note2);

      await waitFor(() => {
        const noteItems = screen.getAllByRole('heading', { level: 3 });
        const noteElements = screen.getAllByClassName('note-item');
        expect(noteElements[0]).toHaveTextContent('Second note');
        expect(noteElements[1]).toHaveTextContent('First note');
      });
    });

    it('should deduplicate notes with same version', async () => {
      render(<App />);

      const note: Note = {
        id: 1,
        text: 'Test note',
        version: 1,
        created_at: '2026-02-01T12:00:00Z',
      };

      onNoteCallback?.(note);
      onNoteCallback?.(note); // Call again with same note

      await waitFor(() => {
        expect(screen.getByText('1 note')).toBeInTheDocument();
      });
    });

    it('should display note version and creation time', async () => {
      render(<App />);

      const testNote: Note = {
        id: 1,
        text: 'Test note',
        version: 5,
        created_at: '2026-02-01T12:00:00Z',
      };

      onNoteCallback?.(testNote);

      await waitFor(() => {
        expect(screen.getByText('v5')).toBeInTheDocument();
        expect(screen.getByText(/2\/1\/2026/)).toBeInTheDocument();
      });
    });

    it('should use note version as key for mapping', async () => {
      render(<App />);

      const note: Note = {
        id: 1,
        text: 'Test note',
        version: 1,
        created_at: '2026-02-01T12:00:00Z',
      };

      onNoteCallback?.(note);

      await waitFor(() => {
        const noteElement = screen.getByText('Test note').closest('.note-item');
        expect(noteElement).toBeInTheDocument();
      });
    });
  });

  describe('Modal and Form', () => {
    it('should not display modal initially', () => {
      render(<App />);
      expect(screen.queryByText('Create New Note')).not.toBeInTheDocument();
    });

    it('should open modal when FAB is clicked', async () => {
      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      expect(screen.getByText('Create New Note')).toBeInTheDocument();
    });

    it('should close modal when close button is clicked', async () => {
      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const closeButton = screen.getByLabelText('Close');
      fireEvent.click(closeButton);

      await waitFor(() => {
        expect(screen.queryByText('Create New Note')).not.toBeInTheDocument();
      });
    });

    it('should close modal when Cancel button is clicked', async () => {
      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const cancelButton = screen.getByText('Cancel');
      fireEvent.click(cancelButton);

      await waitFor(() => {
        expect(screen.queryByText('Create New Note')).not.toBeInTheDocument();
      });
    });

    it('should close modal when clicking outside modal', async () => {
      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const overlay = screen.getByText('Create New Note').closest('.modal').parentElement;
      fireEvent.click(overlay!);

      await waitFor(() => {
        expect(screen.queryByText('Create New Note')).not.toBeInTheDocument();
      });
    });

    it('should not close modal when clicking inside modal content', async () => {
      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const modal = screen.getByText('Create New Note').closest('.modal');
      fireEvent.click(modal!);

      expect(screen.getByText('Create New Note')).toBeInTheDocument();
    });
  });

  describe('Form Submission', () => {
    it('should update textarea value on input', async () => {
      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, 'Test note content');

      expect(textarea).toHaveValue('Test note content');
    });

    it('should disable submit button when textarea is empty', async () => {
      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const submitButton = screen.getByText('Create Note') as HTMLButtonElement;
      expect(submitButton.disabled).toBe(true);
    });

    it('should enable submit button when textarea has content', async () => {
      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, 'Test note content');

      const submitButton = screen.getByText('Create Note') as HTMLButtonElement;
      expect(submitButton.disabled).toBe(false);
    });

    it('should disable submit button for whitespace-only input', async () => {
      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, '   ');

      const submitButton = screen.getByText('Create Note') as HTMLButtonElement;
      expect(submitButton.disabled).toBe(true);
    });

    it('should submit form and create note', async () => {
      mockNotesService.createNote.mockResolvedValue(undefined);

      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, 'Test note content');

      const submitButton = screen.getByText('Create Note');
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(mockNotesService.createNote).toHaveBeenCalledWith('Test note content');
      });
    });

    it('should clear textarea after successful submission', async () => {
      mockNotesService.createNote.mockResolvedValue(undefined);

      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?") as HTMLTextAreaElement;
      await userEvent.type(textarea, 'Test note content');

      const submitButton = screen.getByText('Create Note');
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(textarea.value).toBe('');
      });
    });

    it('should close modal after successful submission', async () => {
      mockNotesService.createNote.mockResolvedValue(undefined);

      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, 'Test note content');

      const submitButton = screen.getByText('Create Note');
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.queryByText('Create New Note')).not.toBeInTheDocument();
      });
    });

    it('should trim whitespace before submitting', async () => {
      mockNotesService.createNote.mockResolvedValue(undefined);

      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, '  Test note  ');

      const submitButton = screen.getByText('Create Note');
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(mockNotesService.createNote).toHaveBeenCalledWith('Test note');
      });
    });

    it('should handle form submission errors', async () => {
      mockNotesService.createNote.mockRejectedValue(new Error('Network error'));

      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, 'Test note');

      const submitButton = screen.getByText('Create Note');
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('Network error')).toBeInTheDocument();
      });
    });

    it('should disable form controls while submitting', async () => {
      mockNotesService.createNote.mockImplementation(
        () => new Promise(resolve => setTimeout(resolve, 100))
      );

      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?") as HTMLTextAreaElement;
      await userEvent.type(textarea, 'Test note');

      const submitButton = screen.getByText('Create Note') as HTMLButtonElement;
      const cancelButton = screen.getByText('Cancel') as HTMLButtonElement;

      fireEvent.click(submitButton);

      expect(submitButton.textContent).toBe('Creating...');
      expect(submitButton.disabled).toBe(true);
      expect(cancelButton.disabled).toBe(true);
      expect(textarea.disabled).toBe(true);
    });

    it('should show "Creating..." button text while submitting', async () => {
      mockNotesService.createNote.mockImplementation(
        () => new Promise(resolve => setTimeout(resolve, 100))
      );

      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, 'Test note');

      const submitButton = screen.getByText('Create Note');
      fireEvent.click(submitButton);

      expect(screen.getByText('Creating...')).toBeInTheDocument();
    });

    it('should clear error on successful submission', async () => {
      mockNotesService.createNote.mockRejectedValueOnce(new Error('First error'));

      render(<App />);
      let fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      let textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, 'Test note');

      let submitButton = screen.getByText('Create Note');
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('First error')).toBeInTheDocument();
      });

      // Now retry with success
      mockNotesService.createNote.mockResolvedValueOnce(undefined);

      // Clear for next attempt
      fireEvent.click(screen.getByLabelText('Add new note'));
      textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.clear(textarea);
      await userEvent.type(textarea, 'Second note');

      submitButton = screen.getByText('Create Note');
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.queryByText('First error')).not.toBeInTheDocument();
      });
    });

    it('should prevent empty submission', async () => {
      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const form = screen.getByText('Create New Note').closest('form');
      fireEvent.submit(form!);

      expect(mockNotesService.createNote).not.toHaveBeenCalled();
    });
  });

  describe('Edge Cases', () => {
    it('should handle generic error objects', async () => {
      mockNotesService.createNote.mockRejectedValue({ message: 'Unknown error' });

      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, 'Test note');

      const submitButton = screen.getByText('Create Note');
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('Failed to create note')).toBeInTheDocument();
      });
    });

    it('should handle very long note text', async () => {
      mockNotesService.createNote.mockResolvedValue(undefined);

      render(<App />);
      const fab = screen.getByLabelText('Add new note');
      fireEvent.click(fab);

      const longText = 'a'.repeat(500);
      const textarea = screen.getByPlaceholderText("What's on your mind?");
      await userEvent.type(textarea, longText);

      const submitButton = screen.getByText('Create Note');
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(mockNotesService.createNote).toHaveBeenCalledWith(longText);
      });
    });

    it('should handle singular note count label', async () => {
      render(<App />);

      const note: Note = {
        id: 1,
        text: 'Single note',
        version: 1,
        created_at: '2026-02-01T12:00:00Z',
      };

      onNoteCallback?.(note);

      await waitFor(() => {
        expect(screen.getByText('1 note')).toBeInTheDocument();
      });
    });

    it('should handle plural note count label', async () => {
      render(<App />);

      const note1: Note = {
        id: 1,
        text: 'Note 1',
        version: 1,
        created_at: '2026-02-01T12:00:00Z',
      };

      const note2: Note = {
        id: 2,
        text: 'Note 2',
        version: 2,
        created_at: '2026-02-01T12:01:00Z',
      };

      onNoteCallback?.(note1);
      onNoteCallback?.(note2);

      await waitFor(() => {
        expect(screen.getByText('2 notes')).toBeInTheDocument();
      });
    });
  });
});
