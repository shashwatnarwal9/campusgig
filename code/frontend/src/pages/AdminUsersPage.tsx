import { type FormEvent, useCallback, useEffect, useState } from 'react';

import { AdminTabs } from '../components/admin/AdminTabs';
import { Pagination } from '../components/gigs/Pagination';
import { Alert } from '../components/ui/Alert';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { Spinner } from '../components/ui/Spinner';
import { useAuth } from '../hooks/useAuth';
import { formatDate } from '../lib/format';
import { adminApi } from '../services/adminApi';
import { errorMessage } from '../services/apiClient';
import type { AdminUser } from '../types/admin';
import type { Page } from '../types/gig';

type RoleFilter = AdminUser['role'] | '';

const ROLE_FILTERS: { value: RoleFilter; label: string }[] = [
  { value: '', label: 'Everyone' },
  { value: 'ADMIN', label: 'Administrators' },
  { value: 'STUDENT', label: 'Students' },
];

/** FR-2.8: only an administrator grants or revokes administrator, and it is audited. */
export function AdminUsersPage() {
  const { user: me } = useAuth();
  const [term, setTerm] = useState('');
  const [query, setQuery] = useState('');
  const [role, setRole] = useState<RoleFilter>('');
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<Page<AdminUser> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        setResult(await adminApi.users({ q: query, role, page }, signal));
      } catch (caught) {
        if (!signal?.aborted) setError(errorMessage(caught));
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [query, role, page],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const search = (event: FormEvent) => {
    event.preventDefault();
    setQuery(term.trim());
    setPage(1);
  };

  const changeRole = async (target: AdminUser) => {
    const next = target.role === 'ADMIN' ? 'STUDENT' : 'ADMIN';
    setError(null);
    setBusy(target.id);
    try {
      const updated = await adminApi.setRole(target.id, next);
      setResult((current) =>
        current
          ? { ...current, items: current.items.map((u) => (u.id === updated.id ? updated : u)) }
          : current,
      );
      setNotice(
        next === 'ADMIN'
          ? `${updated.roll_no} is now an administrator.`
          : `${updated.roll_no} is no longer an administrator.`,
      );
      setConfirming(null);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="dashboard">
      <header className="dashboard__header">
        <div>
          <h1 className="dashboard__title">
            Users &amp; <em>Roles</em>
          </h1>
          <p className="dashboard__welcome">
            Find any account and grant or revoke administrator access. Every change is audited.
          </p>
        </div>
      </header>

      <AdminTabs />

      <form className="admin-search" onSubmit={search} role="search">
        <label className="sr-only" htmlFor="user-search">
          Search users
        </label>
        <input
          id="user-search"
          className="field__input"
          type="search"
          placeholder="Search by email, roll number or department"
          maxLength={100}
          value={term}
          onChange={(event) => setTerm(event.target.value)}
        />
        <Button type="submit" variant="secondary">
          Find users
        </Button>
      </form>

      <div className="chip-row" role="tablist" aria-label="Filter by role">
        {ROLE_FILTERS.map((option) => (
          <button
            key={option.label}
            type="button"
            role="tab"
            aria-selected={role === option.value}
            className={`chip${role === option.value ? ' chip--active' : ''}`}
            onClick={() => {
              setRole(option.value);
              setPage(1);
            }}
          >
            {option.label}
          </button>
        ))}
      </div>

      {notice ? <Alert tone="success">{notice}</Alert> : null}
      {error ? <Alert tone="error">{error}</Alert> : null}
      {loading && !result ? <Spinner label="Loading users" /> : null}

      {result && result.items.length === 0 ? (
        <EmptyState title="No users found" description="Try a different search or filter." />
      ) : null}

      {result && result.items.length > 0 ? (
        <>
          <ul className="ledger-list">
            {result.items.map((account) => {
              const isMe = account.id === me?.id;
              const promote = account.role !== 'ADMIN';
              return (
                <li className="ledger-row user-row" key={account.id}>
                  <div>
                    <strong>
                      {account.roll_no}{' '}
                      {account.role === 'ADMIN' ? <span className="tag">Admin</span> : null}
                      {isMe ? <span className="tag tag--mine">You</span> : null}
                    </strong>
                    <p className="field__hint">
                      {account.email} &middot; {account.dept} &middot; Batch {account.batch}{' '}
                      &middot; joined {formatDate(account.created_at)}
                    </p>
                  </div>
                  {isMe ? (
                    <span className="field__hint">Another administrator must change your role.</span>
                  ) : confirming === account.id ? (
                    <div className="contract-actions__row">
                      <Button
                        variant={promote ? 'primary' : 'danger'}
                        onClick={() => changeRole(account)}
                        loading={busy === account.id}
                      >
                        {promote ? 'Confirm: make admin' : 'Confirm: remove admin'}
                      </Button>
                      <Button variant="ghost" onClick={() => setConfirming(null)}>
                        Cancel
                      </Button>
                    </div>
                  ) : (
                    <Button
                      variant="secondary"
                      onClick={() => setConfirming(account.id)}
                      disabled={busy !== null}
                    >
                      {promote ? 'Make admin' : 'Remove admin'}
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
          <Pagination
            page={result.page}
            totalPages={result.total_pages}
            total={result.total}
            onChange={setPage}
            itemLabel="user"
            ariaLabel="User pages"
          />
        </>
      ) : null}
    </div>
  );
}
