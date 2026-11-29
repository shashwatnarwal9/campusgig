import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { AuthProvider } from '../context/AuthProvider';
import { AppliedGigsPage } from '../pages/AppliedGigsPage';
import { GigDetailsPage } from '../pages/GigDetailsPage';
import { emptyReputation, gig, json, me, mockFetch, poster, worker } from './testUtils';

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Routes>
          <Route path="/gigs/:gigId" element={<GigDetailsPage />} />
          <Route path="/applied" element={<AppliedGigsPage />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

const application = {
  id: 'application-id',
  status: 'APPLIED',
  message: null,
  bid_paise: 250000,
  counter_paise: 220000,
  offer_paise: 250000,
  created_at: '2026-10-21T00:00:00Z',
  updated_at: '2026-10-21T00:00:00Z',
  gig,
};

const applied = (items = [application]) => ({
  summary: {
    total: items.length,
    applied: 1,
    accepted: 0,
    rejected: 0,
    completed: 0,
    withdrawn: 0,
    earned: '0',
    in_progress_value: '0',
  },
  items,
  page: 1,
  page_size: 12,
  total: items.length,
  total_pages: 1,
});

afterEach(() => vi.unstubAllGlobals());

describe('applying with a price (FR-4.9)', () => {
  it('sends the typed price as whole paise', async () => {
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, me(worker));
      if (path.endsWith('/reputation')) return json(200, emptyReputation(poster.id));
      if (path.endsWith('/apply') && method === 'POST') return json(201, application);
      return json(200, gig);
    });
    renderAt('/gigs/gig-id');

    fireEvent.change(await screen.findByLabelText('Your price (₹)'), {
      target: { value: '1750.50' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Apply for this gig' }));

    expect(await screen.findByText(/Application sent/)).toBeInTheDocument();
    const call = calls.find((item) => item.path.endsWith('/apply'));
    expect(call?.body).toEqual({ message: null, bid_paise: 175050 });
  });

  it('applies at the posted pay when the price is left empty', async () => {
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, me(worker));
      if (path.endsWith('/reputation')) return json(200, emptyReputation(poster.id));
      if (path.endsWith('/apply') && method === 'POST') return json(201, application);
      return json(200, gig);
    });
    renderAt('/gigs/gig-id');
    fireEvent.click(await screen.findByRole('button', { name: 'Apply for this gig' }));
    await screen.findByText(/Application sent/);
    expect(calls.find((item) => item.path.endsWith('/apply'))?.body).toEqual({ message: null });
  });

  it('refuses a price that is not an amount, without calling the API', async () => {
    const calls = mockFetch(({ path }) => {
      if (path === '/api/v1/auth/me') return json(200, me(worker));
      if (path.endsWith('/reputation')) return json(200, emptyReputation(poster.id));
      return json(200, gig);
    });
    renderAt('/gigs/gig-id');
    fireEvent.change(await screen.findByLabelText('Your price (₹)'), {
      target: { value: 'lots' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Apply for this gig' }));
    expect(await screen.findByText(/Enter your price/)).toBeInTheDocument();
    expect(calls.some((item) => item.path.endsWith('/apply'))).toBe(false);
  });
});

describe('the Applied page', () => {
  it('accepts a counter-offer', async () => {
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, me(worker));
      if (path.endsWith('/accept-counter') && method === 'POST') {
        return json(200, { ...application, bid_paise: 220000, counter_paise: null });
      }
      return json(200, applied());
    });
    renderAt('/applied');
    fireEvent.click(await screen.findByRole('button', { name: /Accept ₹2,200.00/ }));
    await waitFor(() =>
      expect(calls.some((item) => item.path.endsWith('/application-id/accept-counter'))).toBe(
        true,
      ),
    );
  });

  it('withdraws a pending application (FR-4.8)', async () => {
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, me(worker));
      if (path.endsWith('/withdraw') && method === 'POST') {
        return json(200, { ...application, status: 'WITHDRAWN' });
      }
      return json(200, applied());
    });
    renderAt('/applied');
    fireEvent.click(await screen.findByRole('button', { name: 'Withdraw application' }));
    await waitFor(() =>
      expect(
        calls.some((item) => item.method === 'POST' && item.path.endsWith('/withdraw')),
      ).toBe(true),
    );
  });
});

describe('managing your own gig (FR-3.7)', () => {
  it('withdraws after confirming', async () => {
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, me(poster));
      if (path.endsWith('/reputation')) return json(200, emptyReputation(poster.id));
      if (path.endsWith('/applications')) return json(200, []);
      if (path.endsWith('/withdraw') && method === 'POST') {
        return json(200, { ...gig, state: 'WITHDRAWN' });
      }
      return json(200, gig);
    });
    renderAt('/gigs/gig-id');

    fireEvent.click(await screen.findByRole('button', { name: 'Withdraw' }));
    fireEvent.click(screen.getByRole('button', { name: 'Yes, withdraw' }));
    expect(await screen.findAllByText('Withdrawn')).not.toHaveLength(0);
    expect(calls.some((item) => item.path === '/api/v1/gigs/gig-id/withdraw')).toBe(true);
  });

  it('sends a counter-offer to an applicant', async () => {
    const applicant = {
      id: 'application-id',
      status: 'APPLIED',
      message: null,
      bid_paise: 250000,
      counter_paise: null,
      offer_paise: 250000,
      created_at: '2026-10-21T00:00:00Z',
      applicant: worker,
      reputation: emptyReputation(worker.id),
    };
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, me(poster));
      if (path.endsWith('/reputation')) return json(200, emptyReputation(poster.id));
      if (path.endsWith('/applications')) return json(200, [applicant]);
      if (path.endsWith('/counter') && method === 'POST') {
        return json(200, { ...applicant, counter_paise: 220000 });
      }
      return json(200, gig);
    });
    renderAt('/gigs/gig-id');

    fireEvent.click(await screen.findByRole('button', { name: 'Counter-offer' }));
    fireEvent.change(screen.getByLabelText('Counter-offer in rupees'), {
      target: { value: '2200' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));
    expect(await screen.findByText(/you offered ₹2,200.00/)).toBeInTheDocument();
    expect(calls.find((item) => item.path.endsWith('/counter'))?.body).toEqual({
      amount_paise: 220000,
    });
  });
});
