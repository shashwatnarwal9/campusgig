import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { PlatformStatsStrip } from '../components/stats/PlatformStatsStrip';
import { AuthProvider } from '../context/AuthProvider';
import { ProfileProvider } from '../context/ProfileProvider';
import { AppLayout } from '../layouts/AppLayout';
import { AdminAuditPage } from '../pages/AdminAuditPage';
import { AdminOverviewPage } from '../pages/AdminOverviewPage';
import { AdminUsersPage } from '../pages/AdminUsersPage';
import { GigDetailsPage } from '../pages/GigDetailsPage';
import { emptyReputation, gig, json, me, mockFetch, poster, worker } from './testUtils';

const admin = { id: 'admin-id', roll_no: '102100099', dept: 'Admin Office', batch: 2020 };

const stats = {
  registered_users: 1234,
  new_users_7d: 12,
  open_gigs: 40,
  gigs_posted: 300,
  contracts_live: 7,
  contracts_completed: 150,
  ratings: 90,
  average_rating: 4.62,
};

const page = <T,>(items: T[]) => ({
  items,
  page: 1,
  page_size: 20,
  total: items.length,
  total_pages: 1,
});

function renderAt(path: string, element: JSX.Element, routePath = path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Routes>
          <Route path={routePath} element={element} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe('platform statistics', () => {
  it('shows the live registered-user count on the dashboard strip', async () => {
    mockFetch(() => json(200, stats));
    render(<PlatformStatsStrip />);
    expect(await screen.findByText('1,234')).toBeInTheDocument();
    expect(screen.getByText('Students on CampusGig')).toBeInTheDocument();
    expect(screen.getByText('+12 this week')).toBeInTheDocument();
    expect(screen.getByText('★ 4.6')).toBeInTheDocument();
  });

  it('stays out of the way when the figures cannot load', async () => {
    const calls = mockFetch(() => json(500, { detail: { code: 'x', message: 'down' } }));
    const { container } = render(<PlatformStatsStrip />);
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(container).toBeEmptyDOMElement();
  });
});

describe('admin overview and reconciliation', () => {
  it('runs reconciliation and shows a failed check', async () => {
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, me(admin, 'ADMIN'));
      if (path === '/api/v1/admin/reconciliation' && method === 'POST') {
        return json(200, {
          generated_at: '2026-11-29T00:00:00Z',
          ok: false,
          checks: [
            {
              code: 'ledger_sums_to_zero',
              label: 'Every entry in the ledger sums to zero',
              expected: 0,
              actual: 0,
              ok: true,
            },
            {
              code: 'contracts_with_wrong_escrow',
              label: 'Contracts whose escrow differs from what their status requires',
              expected: 0,
              actual: 1,
              ok: false,
            },
          ],
          contract_mismatches: [
            {
              contract_id: 'c1',
              gig_title: 'Tampered contract',
              status: 'ACCEPTED',
              expected_held_paise: 450000,
              actual_held_paise: 0,
            },
          ],
          account_mismatches: [],
          totals: {
            deposited_paise: 0,
            available_paise: 0,
            held_paise: 0,
            platform_paise: 0,
            escrow_owed_paise: 0,
          },
        });
      }
      return json(200, {
        ...stats,
        users_by_role: { STUDENT: 1230, ADMIN: 4 },
        gigs_by_state: { OPEN: 40, CLOSED: 260 },
        applications_by_status: { APPLIED: 10 },
        contracts_by_status: { RELEASED: 150 },
        open_disputes: 2,
        escrow_held_paise: 1250000,
        deposited_paise: 99900000,
      });
    });
    renderAt('/admin', <AdminOverviewPage />);

    expect(await screen.findByText('1,234')).toBeInTheDocument();
    expect(screen.getByText('₹12,500.00')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Run reconciliation' }));

    expect(await screen.findByText(/1 of 2 checks failed/)).toBeInTheDocument();
    expect(screen.getByText('Tampered contract')).toBeInTheDocument();
    expect(screen.getAllByText('Fail')).toHaveLength(1);
    expect(calls.some((call) => call.method === 'POST')).toBe(true);
  });
});

describe('admin users', () => {
  it('promotes a student after confirming, and never offers to change your own role', async () => {
    const student = {
      id: 'student-id',
      email: 'student@thapar.edu',
      roll_no: '102100005',
      dept: 'Civil',
      batch: 2026,
      role: 'STUDENT',
      created_at: '2026-10-01T00:00:00Z',
    };
    const self = { ...me(admin, 'ADMIN') };
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, self);
      if (path.endsWith('/role') && method === 'POST') {
        return json(200, { ...student, role: 'ADMIN' });
      }
      return json(200, page([self, student]));
    });
    renderAt('/admin/users', <AdminUsersPage />);

    expect(await screen.findByText(/Another administrator must change your role/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Make admin' }));
    fireEvent.click(screen.getByRole('button', { name: 'Confirm: make admin' }));

    expect(await screen.findByText('102100005 is now an administrator.')).toBeInTheDocument();
    const call = calls.find((item) => item.path.endsWith('/role'));
    expect(call?.path).toBe('/api/v1/admin/users/student-id/role');
    expect(call?.body).toEqual({ role: 'ADMIN' });
  });
});

describe('audit log', () => {
  it('describes each entry and filters by group', async () => {
    const calls = mockFetch(({ path }) => {
      if (path === '/api/v1/auth/me') return json(200, me(admin, 'ADMIN'));
      return json(
        200,
        page([
          {
            id: 'a1',
            created_at: '2026-11-29T00:00:00Z',
            actor: admin,
            action: 'ROLE_CHANGED',
            target_type: 'user',
            target_id: 'student-id',
            details: { from: 'STUDENT', to: 'ADMIN', roll_no: '102100005' },
          },
          {
            id: 'a2',
            created_at: '2026-11-28T00:00:00Z',
            actor: null,
            action: 'LEDGER_ESCROW_RELEASE',
            target_type: 'ledger_transaction',
            target_id: 't1',
            details: { amount_paise: 450000 },
          },
        ]),
      );
    });
    renderAt('/admin/audit', <AdminAuditPage />);

    expect(await screen.findByText('102100005: STUDENT → ADMIN')).toBeInTheDocument();
    expect(screen.getByText('Escrow released to worker')).toBeInTheDocument();
    expect(screen.getByText(/By the system/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Money' }));
    await waitFor(() =>
      expect(calls.some((call) => call.search.get('group') === 'money')).toBe(true),
    );
  });
});

describe('takedown (FR-8.8)', () => {
  it('lets an administrator take down an open gig with a reason', async () => {
    const calls = mockFetch(({ path, method }) => {
      if (path === '/api/v1/auth/me') return json(200, me(admin, 'ADMIN'));
      if (path.endsWith('/reputation')) return json(200, emptyReputation(poster.id));
      if (path.endsWith('/takedown') && method === 'POST') {
        return json(200, {
          ...gig,
          state: 'TAKEN_DOWN',
          takedown_reason: 'Selling exam answers is prohibited.',
          taken_down_at: '2026-11-29T00:00:00Z',
        });
      }
      return json(200, gig);
    });
    renderAt('/gigs/gig-id', <GigDetailsPage />, '/gigs/:gigId');

    fireEvent.click(await screen.findByRole('button', { name: 'Take down this gig' }));
    fireEvent.change(screen.getByLabelText('Why is this gig prohibited?'), {
      target: { value: 'Selling exam answers is prohibited.' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Take down gig' }));

    expect(
      await screen.findByText(/An administrator took this gig down/),
    ).toBeInTheDocument();
    expect(calls.find((call) => call.path.endsWith('/takedown'))?.body).toEqual({
      reason: 'Selling exam answers is prohibited.',
    });
  });

  it('is not offered to students', async () => {
    mockFetch(({ path }) => {
      if (path === '/api/v1/auth/me') return json(200, me(worker));
      if (path.endsWith('/reputation')) return json(200, emptyReputation(poster.id));
      return json(200, gig);
    });
    renderAt('/gigs/gig-id', <GigDetailsPage />, '/gigs/:gigId');
    await screen.findByText(gig.title);
    expect(screen.queryByRole('button', { name: 'Take down this gig' })).not.toBeInTheDocument();
  });
});

describe('navigation', () => {
  function renderShell(user: ReturnType<typeof me>) {
    mockFetch(({ path }) => {
      if (path === '/api/v1/auth/me') return json(200, user);
      if (path === '/api/v1/profile') {
        return json(200, { ...user, bio: null, avatar_url: null, resume_url: null });
      }
      return json(200, {});
    });
    return render(
      <MemoryRouter initialEntries={['/gigs']}>
        <AuthProvider>
          <ProfileProvider>
            <Routes>
              <Route element={<AppLayout />}>
                <Route path="/gigs" element={<p>board</p>} />
              </Route>
            </Routes>
          </ProfileProvider>
        </AuthProvider>
      </MemoryRouter>,
    );
  }

  it('hides administrator destinations from students on the phone tab bar', async () => {
    const { container } = renderShell(me(worker));
    await screen.findByText('board');
    const tabbar = container.querySelector('.tabbar') as HTMLElement;
    await waitFor(() => expect(within(tabbar).getByText('Gigs')).toBeInTheDocument());
    expect(within(tabbar).queryByText('Disputes')).not.toBeInTheDocument();
    expect(within(tabbar).queryByText('Admin')).not.toBeInTheDocument();
  });

  it('shows them to administrators', async () => {
    const { container } = renderShell(me(admin, 'ADMIN'));
    await screen.findByText('board');
    const tabbar = container.querySelector('.tabbar') as HTMLElement;
    await waitFor(() => expect(within(tabbar).getByText('Admin')).toBeInTheDocument());
    expect(within(tabbar).getByText('Disputes')).toBeInTheDocument();
  });
});
