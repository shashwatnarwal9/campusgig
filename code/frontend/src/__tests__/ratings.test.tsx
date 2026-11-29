import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ReputationBadge } from '../components/reputation/ReputationBadge';
import { AuthProvider } from '../context/AuthProvider';
import { ContractDetailsPage } from '../pages/ContractDetailsPage';
import { emptyReputation, json, me, mockFetch, poster, worker } from './testUtils';

const contract = {
  id: 'contract-id',
  gig_id: 'gig-id',
  status: 'RELEASED',
  gig_title: 'Build a student portfolio',
  amount_paise: 450000,
  created_at: '2026-10-20T00:00:00Z',
  poster,
  worker,
  application_id: 'application-id',
  gig_description: 'Create a responsive portfolio from the approved fictional brief.',
  gig_category: 'DEVELOPMENT',
  deadline: '2026-11-20T00:00:00Z',
  duration_days: 4,
  confirmation_deadline: null,
  revisions_used: 0,
  updated_at: '2026-10-20T00:00:00Z',
  history: [],
  deliverables: [],
  dispute: null,
  ratings: [],
  max_revisions: 2,
  escrow_held_paise: 0,
};

const rating = {
  id: 'rating-id',
  contract_id: 'contract-id',
  score: 4,
  comment: 'Clear brief and quick feedback.',
  created_at: '2026-10-25T00:00:00Z',
  rater: worker,
  ratee: poster,
};

function renderContract() {
  return render(
    <MemoryRouter initialEntries={['/contracts/contract-id']}>
      <AuthProvider>
        <Routes>
          <Route path="/contracts/:contractId" element={<ContractDetailsPage />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe('rating a settled contract (FR-8.6)', () => {
  it('sends the chosen score and comment, then shows it as final', async () => {
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, me(worker));
      if (path.endsWith('/ratings') && method === 'POST') {
        return json(201, { ...contract, ratings: [rating] });
      }
      return json(200, contract);
    });
    renderContract();

    fireEvent.click(await screen.findByRole('radio', { name: '4 stars' }));
    fireEvent.change(screen.getByLabelText('Comment (optional)'), {
      target: { value: 'Clear brief and quick feedback.' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Submit rating' }));

    expect(await screen.findByText(/Ratings cannot be changed/)).toBeInTheDocument();
    expect(screen.getByText('Clear brief and quick feedback.')).toBeInTheDocument();
    expect(calls.find((call) => call.path.endsWith('/ratings'))?.body).toEqual({
      score: 4,
      comment: 'Clear brief and quick feedback.',
    });
  });

  it('asks for a score before submitting', async () => {
    const calls = mockFetch(({ path }) =>
      path === '/api/v1/auth/me' ? json(200, me(worker)) : json(200, contract),
    );
    renderContract();
    fireEvent.click(await screen.findByRole('button', { name: 'Submit rating' }));
    expect(await screen.findByText(/Choose a score/)).toBeInTheDocument();
    expect(calls.some((call) => call.path.endsWith('/ratings'))).toBe(false);
  });

  it('offers no rating while the contract is still running', async () => {
    mockFetch(({ path }) =>
      path === '/api/v1/auth/me'
        ? json(200, me(worker))
        : json(200, { ...contract, status: 'ACCEPTED', escrow_held_paise: 450000 }),
    );
    renderContract();
    await screen.findByText('Build a student portfolio');
    expect(screen.queryByRole('button', { name: 'Submit rating' })).not.toBeInTheDocument();
  });
});

describe('ReputationBadge', () => {
  it('shows the average and count', () => {
    render(
      <ReputationBadge
        reputation={{
          ...emptyReputation(worker.id),
          ratings_count: 3,
          average_score: 4.33,
          as_worker: { ratings_count: 3, average_score: 4.33 },
        }}
        capacity="worker"
      />,
    );
    expect(screen.getByText(/4\.3/)).toBeInTheDocument();
    expect(screen.getByText(/3 ratings/)).toBeInTheDocument();
  });

  it('says so when there are no ratings yet', () => {
    render(<ReputationBadge reputation={emptyReputation(worker.id)} />);
    expect(screen.getByText('No ratings yet')).toBeInTheDocument();
  });
});
