import { motion } from 'framer-motion';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { StatCard } from '../components/applications/StatCard';
import { Pagination } from '../components/gigs/Pagination';
import { StatusPill } from '../components/applications/StatusPill';
import { Alert } from '../components/ui/Alert';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { Spinner } from '../components/ui/Spinner';
import {
  formatBudget,
  formatCategory,
  formatDate,
  formatPaise,
  formatPostedAgo,
} from '../lib/format';
import { errorMessage } from '../services/apiClient';
import { applicationApi } from '../services/applicationApi';
import {
  APPLICATION_STATUSES,
  type ApplicationStatus,
  type MyApplications,
} from '../types/application';

type Filter = ApplicationStatus | 'ALL';

const FILTERS: Filter[] = ['ALL', ...APPLICATION_STATUSES];

export function AppliedGigsPage() {
  const [data, setData] = useState<MyApplications | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>('ALL');
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      setData(await applicationApi.mine({
        page,
        page_size: 12,
        status: filter === 'ALL' ? undefined : filter,
      }, signal));
    } catch (caught) {
      if (signal?.aborted) return;
      setError(errorMessage(caught));
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [filter, page]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const act = async (applicationId: string, action: () => Promise<unknown>) => {
    setActionError(null);
    setBusy(applicationId);
    try {
      await action();
      await load();
    } catch (caught) {
      setActionError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  };

  if (loading && !data) {
    return (
      <div className="dashboard__loading">
        <Spinner label="Loading your applications" />
      </div>
    );
  }

  if (error) {
    return <Alert tone="error">{error}</Alert>;
  }

  const summary = data?.summary;

  return (
    <div className="dashboard">
      <header className="dashboard__header">
        <div>
          <h1 className="dashboard__title">
            Your <em>Applications</em>
          </h1>
          <p className="dashboard__welcome">
            Everything you have applied for, and how it is going.
          </p>
        </div>
      </header>

      {summary ? (
        <motion.div
          className="stat-row"
          initial="hidden"
          animate="visible"
          variants={{ hidden: {}, visible: { transition: { staggerChildren: 0.05 } } }}
        >
          <StatCard
            label="Earned"
            value={formatBudget(summary.earned)}
            tone="success"
            note="Paid out from escrow"
          />
          <StatCard
            label="In progress"
            value={formatBudget(summary.in_progress_value)}
            note={`${summary.accepted} accepted`}
          />
          <StatCard label="Applications" value={String(summary.total)} note="All time" />
          <StatCard
            label="Awaiting reply"
            value={String(summary.applied)}
            note={`${summary.completed} completed`}
          />
        </motion.div>
      ) : null}

      <p className="payments-note">
        Earned is what escrow has paid into your wallet for confirmed or ruled contracts. In
        progress is the agreed amount of contracts still awaiting delivery or review. Wallet
        balances are simulated; no real money moves.
      </p>

      <div className="section-head">
        <span className="section-head__bar" aria-hidden="true" />
        <h2 className="section-head__title">Applications</h2>
      </div>

      {actionError ? <Alert tone="error">{actionError}</Alert> : null}

      <div className="chip-row" role="tablist" aria-label="Filter applications">
        {FILTERS.map((option) => (
          <button
            key={option}
            role="tab"
            type="button"
            aria-selected={filter === option}
            className={`chip${filter === option ? ' chip--active' : ''}`}
            onClick={() => { setFilter(option); setPage(1); }}
          >
            {option === 'ALL' ? 'All' : formatCategory(option)}
          </button>
        ))}
      </div>

      {data?.items.length === 0 ? (
        <EmptyState
          title={filter === 'ALL' ? 'No applications yet' : 'Nothing in this state'}
          description={
            filter === 'ALL'
              ? 'Browse the gigs board and apply to something that fits your timetable.'
              : 'Try another filter to see the rest of your applications.'
          }
          action={
            <Link className="btn btn--primary" to="/gigs">
              Browse gigs
            </Link>
          }
        />
      ) : (
        <motion.ul
          className="application-list"
          initial="hidden"
          animate="visible"
          variants={{ hidden: {}, visible: { transition: { staggerChildren: 0.04 } } }}
        >
          {data?.items.map((item) => (
            <motion.li
              key={item.id}
              className="application-row"
              variants={{ hidden: { opacity: 0, y: 10 }, visible: { opacity: 1, y: 0 } }}
              transition={{ duration: 0.2, ease: 'easeOut' }}
            >
              <div className="application-row__main">
                <div className="application-row__top">
                  <span className="tag">{formatCategory(item.gig.category)}</span>
                  <StatusPill status={item.status} />
                </div>
                <h3 className="application-row__title">
                  <Link to={`/gigs/${item.gig.id}`}>{item.gig.title}</Link>
                </h3>
                <p className="application-row__description">{item.gig.short_description}</p>
                {item.message ? (
                  <p className="application-row__message">
                    <span>Your note:</span> {item.message}
                  </p>
                ) : null}
                {item.status === 'APPLIED' && item.counter_paise !== null ? (
                  <div className="counter-offer">
                    <p>
                      The poster offered <strong>{formatPaise(item.counter_paise)}</strong> instead
                      of your {formatPaise(item.offer_paise)}.
                    </p>
                    <Button
                      onClick={() =>
                        act(item.id, () => applicationApi.acceptCounter(item.id))
                      }
                      loading={busy === item.id}
                    >
                      Accept {formatPaise(item.counter_paise)}
                    </Button>
                  </div>
                ) : null}
                {item.status === 'APPLIED' ? (
                  <div className="application-row__actions">
                    <Button
                      variant="ghost"
                      onClick={() => act(item.id, () => applicationApi.withdraw(item.id))}
                      disabled={busy !== null}
                    >
                      Withdraw application
                    </Button>
                  </div>
                ) : null}
              </div>

              <dl className="application-row__facts">
                <div>
                  <dt>{item.bid_paise === null ? 'Pay' : 'Your bid'}</dt>
                  <dd className="gig-card__budget">
                    {item.bid_paise === null
                      ? formatBudget(item.gig.budget)
                      : formatPaise(item.bid_paise)}
                  </dd>
                </div>
                <div>
                  <dt>Deadline</dt>
                  <dd>{formatDate(item.gig.deadline)}</dd>
                </div>
                <div>
                  <dt>Applied</dt>
                  <dd>{formatPostedAgo(item.created_at)}</dd>
                </div>
              </dl>
            </motion.li>
          ))}
        </motion.ul>
      )}
      {data && data.total > 0 ? (
        <Pagination
          page={data.page}
          totalPages={data.total_pages}
          total={data.total}
          onChange={setPage}
          itemLabel="application"
          ariaLabel="Application pages"
        />
      ) : null}
    </div>
  );
}
