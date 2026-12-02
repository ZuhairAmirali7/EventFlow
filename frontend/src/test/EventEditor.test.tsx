import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes } from 'react-router-dom';
import { vi } from 'vitest';
import EventEditor from '@/pages/organizer/EventEditor';
import { jsonResponse, renderApp } from './helpers';

const fetchMock = vi.fn();
beforeEach(() => { fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock); });
afterEach(() => vi.unstubAllGlobals());

describe('EventEditor server validation errors', () => {
  it('shows error.details.fields inline next to the matching inputs', async () => {
    fetchMock.mockResolvedValue(jsonResponse({
      error: { code: 'VALIDATION_ERROR', message: 'Request validation failed', details: { errors: [], fields: { starts_at: 'Start is not a valid date', title: 'Title is too long' } } },
    }, 422));
    const user = userEvent.setup();
    renderApp(<Routes><Route path="/organizer/events/new" element={<EventEditor />} /></Routes>, '/organizer/events/new');
    await user.type(screen.getByLabelText(/^Title/), 'My event');
    await user.type(screen.getByLabelText(/^Description/), 'Something');
    await user.selectOptions(screen.getByLabelText(/^Category/), 'tech');
    await user.type(screen.getByLabelText(/^Venue/), 'Hall');
    await user.type(screen.getByLabelText(/^City/), 'Lahore');
    await user.type(screen.getByLabelText(/^Starts/), '2099-01-01T10:00');
    await user.type(screen.getByLabelText(/^Ends/), '2099-01-01T12:00');
    await user.type(screen.getByLabelText(/^Tier 1 name/), 'GA');
    await user.click(screen.getByRole('button', { name: /create draft/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(await screen.findByText('Title is too long')).toBeInTheDocument();
    expect(screen.getByText('Start is not a valid date')).toBeInTheDocument();
  });
});
