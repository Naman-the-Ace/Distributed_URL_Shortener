import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ShortenForm from './ShortenForm';

const created = { short_code: 'test-link', short_url: 'http://localhost/test-link', original_url: 'https://example.com/docs', created_at: new Date().toISOString(), expires_at: null, is_active: true, click_count: 0, is_custom_alias: true };

describe('ShortenForm', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    cleanup();
  });
  it('creates a URL and copies the generated short URL', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(created), { status: 201, headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup();
    render(<MemoryRouter><ShortenForm/></MemoryRouter>);
    await user.type(screen.getByLabelText('Destination URL'), 'https://example.com/docs');
    await user.type(screen.getByLabelText(/Custom alias/), 'test-link');
    await user.click(screen.getByRole('button', { name: /Generate short link/ }));
    expect(await screen.findByText('LINK DEPLOYED')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/urls', expect.objectContaining({ method: 'POST', credentials: 'include' }));
    const clipboardSpy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined);
    await user.click(screen.getByRole('button', { name: /Copy short URL/ }));
    expect(clipboardSpy).toHaveBeenCalledWith(created.short_url);
    expect(await screen.findByText('Copied')).toBeInTheDocument();
  });

  it('shows a real API conflict and removes a previous result', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: 'alias_exists', message: 'Alias already exists', request_id: 'test' } }), { status: 409 })));
    const user = userEvent.setup();
    render(<MemoryRouter><ShortenForm/></MemoryRouter>);
    await user.type(screen.getByLabelText('Destination URL'), 'https://example.com');
    await user.click(screen.getByRole('button', { name: /Generate short link/ }, { selector: 'button.generate' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Alias already exists');
    expect(screen.queryByText('LINK DEPLOYED')).not.toBeInTheDocument();
  });

  it('disables submission while the request is pending', async () => {
    let resolve!: (value: Response) => void;
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise<Response>((done) => { resolve = done; })));
    const user = userEvent.setup();
    render(<MemoryRouter><ShortenForm/></MemoryRouter>);
    await user.type(screen.getByLabelText('Destination URL'), 'https://example.com');
    await user.click(screen.getByRole('button', { name: /Generate short link/ }, { selector: 'button.generate' }));
    expect(screen.getByRole('button', { name: /Generating/ }, { selector: 'button.generate' })).toBeDisabled();
    resolve(new Response(JSON.stringify(created), { status: 201 }));
    await waitFor(() => expect(screen.getByRole('button', { name: /Generate short link/ })).toBeEnabled());
  });
});
