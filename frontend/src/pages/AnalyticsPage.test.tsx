import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import AnalyticsPage from './AnalyticsPage';

const emptyAnalytics = { total_clicks: 0, activity: [{ bucket: '2026-12-14', clicks: 0 }], referrers: [], user_agents: [], recent_events: [], url_performance: [] };

describe('AnalyticsPage', () => {
  it('renders backend zero values with honest empty states', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(emptyAnalytics), { status: 200 })));
    render(<MemoryRouter><AnalyticsPage/></MemoryRouter>);
    expect(await screen.findByText('Total clicks')).toBeInTheDocument();
    expect(screen.getByText('Waiting for the first signal')).toBeInTheDocument();
    expect(screen.getByText('No access events')).toBeInTheDocument();
  });

  it('renders an API failure with a retry action', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { message: 'Database unavailable' } }), { status: 503 })));
    render(<MemoryRouter><AnalyticsPage/></MemoryRouter>);
    expect(await screen.findByText('Database unavailable')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
  });
});
