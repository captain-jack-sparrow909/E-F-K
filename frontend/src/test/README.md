# App.tsx Unit Tests

This directory contains comprehensive unit tests for the `App.tsx` component using Vitest and React Testing Library.

## Test Coverage

The test suite covers the following areas:

### Initialization
- Component rendering
- NotesService initialization with callbacks
- Connection and disconnection lifecycle
- Initial disconnected status display

### Connection Status
- Status display for all connection states (connecting, connected-ws, connected-sse, disconnected)
- Status color changes based on connection state
- Proper callback invocation on status changes

### Notes Display
- Empty state rendering
- Note count display (singular/plural)
- Adding notes via callback
- Correct sorting by version (descending)
- Note deduplication for same versions
- Display of note metadata (version, creation time)
- Correct DOM key usage

### Modal and Form
- Modal visibility toggling
- FAB (Floating Action Button) click handling
- Modal close button functionality
- Cancel button functionality
- Outside modal click handling (overlay click)
- Modal content click handling (prevent close)

### Form Submission
- Textarea input handling
- Submit button state (enabled/disabled based on content)
- Whitespace-only input validation
- Form submission and note creation
- Textarea clearing after successful submission
- Modal closure after successful submission
- Whitespace trimming before submission
- Error handling and display
- Form controls disabling during submission
- "Creating..." button state
- Error clearing on successful retry
- Empty submission prevention

### Edge Cases
- Non-Error object error handling
- Very long note text (up to 500 characters)
- Singular vs plural note count labels

## Running Tests

Install dependencies first:
```bash
npm install
```

Run all tests:
```bash
npm test
```

Run tests in watch mode:
```bash
npm test -- --watch
```

Run tests with UI:
```bash
npm run test:ui
```

Generate coverage report:
```bash
npm run test:coverage
```

## Test Structure

Each test follows the Arrange-Act-Assert (AAA) pattern:
1. **Arrange**: Set up test data and mocks
2. **Act**: Perform the action being tested
3. **Assert**: Verify the results

## Mocking

The `NotesService` is fully mocked to isolate component behavior from service implementation. Mock callbacks are stored in module-level variables and can be invoked to simulate service behavior:

- `onNoteCallback`: Simulates receiving new notes
- `onConnectionChangeCallback`: Simulates connection status changes

## Key Testing Patterns

### Testing State Changes
Uses `waitFor()` to wait for async state updates and React renders.

### Testing User Interactions
Uses `userEvent` from React Testing Library for realistic user interactions and `fireEvent` for specific event scenarios.

### Testing Callbacks
Verifies that the component correctly calls service methods with expected arguments.

### Testing DOM State
Queries the DOM using accessible selectors (labels, text content, roles).

## Notes for Maintenance

- When adding new features to App.tsx, add corresponding tests
- Keep mocks up-to-date with NotesService API changes
- Use `beforeEach` and `afterEach` for consistent test isolation
- Avoid testing implementation details; focus on user-visible behavior
