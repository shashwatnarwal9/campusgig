import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { AuthProvider } from '../context/AuthProvider';
import { AdminDisputePage } from '../pages/AdminDisputePage';
import { ContractDetailsPage } from '../pages/ContractDetailsPage';

const poster = { id: 'poster-id', roll_no: '102100001', dept: 'Design', batch: 2026 };
const worker = { id: 'worker-id', roll_no: '102100002', dept: 'Computer Science', batch: 2025 };
const me = (who: typeof poster, role = 'STUDENT') => ({
  ...who,
  email: `${who.id}@thapar.edu`,
  role,
  created_at: '2026-10-01T00:00:00Z',
});

const contract = {
  id: 'contract-id',
  gig_id: 'gig-id',
  status: 'ACCEPTED',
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
  max_revisions: 2,
  escrow_held_paise: 450000,
};

const deliverable = {
  id: 'deliverable-id',
  filename: 'portfolio.zip',
  size_bytes: 5,
  sha256: 'ab'.repeat(32),
  note: null,
  created_at: '2026-10-21T00:00:00Z',
  uploader: worker,
};

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });

interface Call {
  path: string;
  method: string;
  headers: Headers;
  body: unknown;
}

function mockFetch(handler: (call: Call) => Response) {
  const calls: Call[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const body = init?.body;
      const call = {
        path: new URL(String(input)).pathname,
        method: init?.method ?? 'GET',
        headers: new Headers(init?.headers),
        body: typeof body === 'string' ? JSON.parse(body) : body,
      };
      calls.push(call);
      return Promise.resolve(handler(call));
    }),
  );
  return calls;
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Routes>
          <Route path="/contracts/:contractId" element={<ContractDetailsPage />} />
          <Route path="/admin/disputes/:disputeId" element={<AdminDisputePage />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe('delivery', () => {
  it('uploads to the signed address and submits the file hash', async () => {
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, me(worker));
      if (path.endsWith('/upload-url')) {
        return json(200, {
          url: '/api/v1/storage/contracts/abc/def?expires=1&signature=s',
          expires_at: '2026-10-21T00:05:00Z',
          object_key: 'contracts/abc/def',
          max_bytes: 1000,
        });
      }
      if (method === 'PUT') {
        return json(201, { object_key: 'contracts/abc/def', sha256: 'x', size_bytes: 5 });
      }
      if (path.endsWith('/deliverables') && method === 'POST') {
        return json(201, {
          ...contract,
          status: 'DELIVERED',
          confirmation_deadline: '2026-10-24T00:00:00Z',
          deliverables: [deliverable],
        });
      }
      return json(200, contract);
    });
    renderAt('/contracts/contract-id');

    const file = new File(['hello'], 'portfolio.zip');
    fireEvent.change(await screen.findByLabelText('Deliverable file'), {
      target: { files: [file] },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Deliver work' }));

    expect(await screen.findByText('#1 portfolio.zip')).toBeInTheDocument();
    const put = calls.find((call) => call.method === 'PUT');
    expect(put?.path).toBe('/api/v1/storage/contracts/abc/def');
    expect(put?.body).toBeInstanceOf(Blob);
    const submit = calls.find((call) => call.path.endsWith('/deliverables'));
    expect(submit?.body).toEqual({
      object_key: 'contracts/abc/def',
      // SHA-256 of "hello"
      sha256: '2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824',
      filename: 'portfolio.zip',
      note: null,
    });
  });

  it('lets the poster confirm, retrying with the same key', async () => {
    let failOnce = true;
    const calls = mockFetch(({ path }) => {
      if (path === '/api/v1/auth/me') return json(200, me(poster));
      if (path.endsWith('/confirm')) {
        if (failOnce) {
          failOnce = false;
          return json(503, { detail: { code: 'unavailable', message: 'Try again shortly.' } });
        }
        return json(200, { ...contract, status: 'RELEASED', escrow_held_paise: 0 });
      }
      return json(200, {
        ...contract,
        status: 'DELIVERED',
        confirmation_deadline: '2026-10-24T00:00:00Z',
        deliverables: [deliverable],
      });
    });
    renderAt('/contracts/contract-id');

    const confirmButton = await screen.findByRole('button', { name: /Confirm and release/ });
    expect(screen.getByRole('button', { name: 'Request revision (2 left)' })).toBeEnabled();
    fireEvent.click(confirmButton);
    expect(await screen.findByText('Try again shortly.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Confirm and release/ }));

    await waitFor(() =>
      expect(screen.queryByRole('button', { name: /Confirm and release/ })).toBeNull(),
    );
    const confirms = calls.filter((call) => call.path.endsWith('/confirm'));
    expect(confirms).toHaveLength(2);
    expect(confirms[0].headers.get('Idempotency-Key')).toBeTruthy();
    expect(confirms[1].headers.get('Idempotency-Key')).toBe(
      confirms[0].headers.get('Idempotency-Key'),
    );
  });

  it('shows no actions on a settled contract, and the system as an actor', async () => {
    mockFetch(({ path }) => {
      if (path === '/api/v1/auth/me') return json(200, me(poster));
      return json(200, {
        ...contract,
        status: 'RELEASED',
        escrow_held_paise: 0,
        history: [
          {
            previous_status: 'DELIVERED',
            new_status: 'RELEASED',
            actor: null,
            created_at: '2026-10-25T00:00:00Z',
          },
        ],
      });
    });
    renderAt('/contracts/contract-id');
    expect(await screen.findByText(/By the system/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /confirm|deliver|revision|dispute/i })).toBeNull();
  });
});

describe('admin ruling', () => {
  it('records a split in paise with an idempotency key', async () => {
    const dispute = {
      id: 'dispute-id',
      reason: 'The delivered files are incomplete.',
      created_at: '2026-10-22T00:00:00Z',
      raised_by: poster,
      outcome: null,
      worker_share_paise: null,
      resolution_note: null,
      resolved_at: null,
    };
    const disputeCase = {
      dispute,
      contract: { ...contract, status: 'DISPUTED', dispute, deliverables: [deliverable] },
      timeline: [
        {
          at: '2026-10-21T00:00:00Z',
          kind: 'DELIVERABLE',
          actor: worker,
          title: 'Deliverable uploaded: portfolio.zip',
          detail: null,
          deliverable: {
            ...deliverable,
            download_url: '/x',
            download_expires_at: '2026-10-21T00:05:00Z',
          },
        },
      ],
    };
    const calls = mockFetch(({ path }) => {
      if (path === '/api/v1/auth/me') return json(200, me({ ...poster, id: 'admin-id' }, 'ADMIN'));
      if (path.endsWith('/resolve')) {
        return json(200, {
          ...disputeCase,
          dispute: {
            ...dispute,
            outcome: 'SPLIT',
            worker_share_paise: 270000,
            resolution_note: 'Partly delivered.',
          },
        });
      }
      return json(200, disputeCase);
    });
    renderAt('/admin/disputes/dispute-id');

    expect(await screen.findByText(`SHA-256 ${'ab'.repeat(32)}`)).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText('Split between both parties'));
    fireEvent.change(screen.getByLabelText("Worker's share (₹)"), { target: { value: '2700' } });
    fireEvent.change(screen.getByLabelText('Reason for the ruling'), {
      target: { value: 'Partly delivered.' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Record ruling' }));

    expect(await screen.findByRole('heading', { name: 'Ruling' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Record ruling' })).toBeNull();
    const resolve = calls.find((call) => call.path.endsWith('/resolve'));
    expect(resolve?.body).toEqual({
      outcome: 'SPLIT',
      worker_share_paise: 270000,
      note: 'Partly delivered.',
    });
    expect(resolve?.headers.get('Idempotency-Key')).toBeTruthy();
  });
});
