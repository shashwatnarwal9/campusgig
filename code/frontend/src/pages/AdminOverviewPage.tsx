import { motion } from 'framer-motion';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

import { AdminTabs } from '../components/admin/AdminTabs';
import { StatCard } from '../components/applications/StatCard';
import { Alert } from '../components/ui/Alert';
import { Button } from '../components/ui/Button';
import { Spinner } from '../components/ui/Spinner';
import { formatCategory, formatDate, formatPaise } from '../lib/format';
import { adminApi } from '../services/adminApi';
import { errorMessage } from '../services/apiClient';
import type { AdminOverview, ReconciliationReport } from '../types/admin';

const number = new Intl.NumberFormat('en-IN');

/** Checks whose figures are money show as rupees; the rest are counts. */
const MONEY_CHECKS = new Set([
  'ledger_sums_to_zero',
  'platform_matches_deposits',
  'student_money_matches_deposits',
  'escrow_matches_live_contracts',
]);

function Breakdown({ title, counts }: { title: string; counts: Record<string, number> }) {
  const entries = Object.entries(counts).sort(([, a], [, b]) => b - a);
  return (
    <section className="summary-card">
      <h2 className="summary-card__title">{title}</h2>
      {entries.length === 0 ? (
        <p className="field__hint">Nothing yet.</p>
      ) : (
        <dl className="summary-card__list">
          {entries.map(([key, value]) => (
            <div key={key}>
              <dt>{formatCategory(key)}</dt>
              <dd>{number.format(value)}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}

export function AdminOverviewPage() {
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<ReconciliationReport | null>(null);
  const [running, setRunning] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    adminApi
      .overview(controller.signal)
      .then(setOverview)
      .catch((caught: unknown) => {
        if (!controller.signal.aborted) setError(errorMessage(caught));
      });
    return () => controller.abort();
  }, []);

  const reconcile = async () => {
    setReportError(null);
    setRunning(true);
    try {
      setReport(await adminApi.reconcile());
    } catch (caught) {
      setReportError(errorMessage(caught));
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="dashboard">
      <header className="dashboard__header">
        <div>
          <h1 className="dashboard__title">
            Platform <em>Administration</em>
          </h1>
          <p className="dashboard__welcome">
            Live figures from the database, ledger reconciliation, users and the audit log.
          </p>
        </div>
      </header>

      <AdminTabs />

      {error ? <Alert tone="error">{error}</Alert> : null}
      {!overview && !error ? <Spinner label="Loading platform figures" /> : null}

      {overview ? (
        <>
          <motion.div
            className="stat-row"
            initial="hidden"
            animate="visible"
            variants={{ hidden: {}, visible: { transition: { staggerChildren: 0.05 } } }}
          >
            <StatCard
              label="Registered users"
              value={number.format(overview.registered_users)}
              note={`${number.format(overview.users_by_role.ADMIN ?? 0)} admin · +${number.format(
                overview.new_users_7d,
              )} this week`}
            />
            <StatCard
              label="Open gigs"
              value={number.format(overview.open_gigs)}
              note={`${number.format(overview.gigs_posted)} posted`}
            />
            <StatCard
              label="In escrow"
              value={formatPaise(overview.escrow_held_paise)}
              note={`${number.format(overview.contracts_live)} live contracts`}
            />
            <StatCard
              label="Open disputes"
              value={number.format(overview.open_disputes)}
              note={`${number.format(overview.contracts_completed)} contracts settled`}
              tone={overview.open_disputes ? 'default' : 'success'}
            />
          </motion.div>

          <div className="admin-grid">
            <Breakdown title="Gigs by state" counts={overview.gigs_by_state} />
            <Breakdown title="Applications by status" counts={overview.applications_by_status} />
            <Breakdown title="Contracts by status" counts={overview.contracts_by_status} />
          </div>
          <p className="payments-note">
            Simulated top-ups so far: {formatPaise(overview.deposited_paise)}. No real money moves.
            {overview.open_disputes ? (
              <>
                {' '}
                <Link to="/admin/disputes">Review the open disputes</Link>.
              </>
            ) : null}
          </p>
        </>
      ) : null}

      <section className="panel reconciliation" aria-label="Ledger reconciliation">
        <div className="reconciliation__head">
          <div>
            <h2 className="panel__title">Ledger reconciliation</h2>
            <p className="field__hint">
              Recomputes what every account and contract should hold from the contracts
              themselves and compares it with the ledger. Each run is written to the audit log.
            </p>
          </div>
          <Button onClick={reconcile} loading={running}>
            {report ? 'Run again' : 'Run reconciliation'}
          </Button>
        </div>

        {reportError ? <Alert tone="error">{reportError}</Alert> : null}

        {report ? (
          <>
            <Alert tone={report.ok ? 'success' : 'error'}>
              {report.ok
                ? `All ${report.checks.length} checks passed.`
                : `${report.checks.filter((check) => !check.ok).length} of ${report.checks.length} checks failed.`}{' '}
              Generated {formatDate(report.generated_at)}.
            </Alert>
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Check</th>
                    <th scope="col">Expected</th>
                    <th scope="col">Actual</th>
                    <th scope="col">Result</th>
                  </tr>
                </thead>
                <tbody>
                  {report.checks.map((check) => {
                    const show = (value: number) =>
                      MONEY_CHECKS.has(check.code) ? formatPaise(value) : number.format(value);
                    return (
                      <tr key={check.code} className={check.ok ? '' : 'data-table__row--bad'}>
                        <td>{check.label}</td>
                        <td>{show(check.expected)}</td>
                        <td>{show(check.actual)}</td>
                        <td>
                          <span className={`pill ${check.ok ? 'pill--completed' : 'pill--contract-disputed'}`}>
                            {check.ok ? 'Pass' : 'Fail'}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {report.contract_mismatches.length > 0 ? (
              <>
                <h3 className="reconciliation__subhead">Contracts with the wrong escrow</h3>
                <ul className="ledger-list">
                  {report.contract_mismatches.map((row) => (
                    <li className="ledger-row" key={row.contract_id}>
                      <div>
                        <strong>{row.gig_title}</strong>
                        <p className="field__hint">
                          {row.status} · expected {formatPaise(row.expected_held_paise)} held,
                          ledger holds {formatPaise(row.actual_held_paise)}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </>
            ) : null}

            {report.account_mismatches.length > 0 ? (
              <>
                <h3 className="reconciliation__subhead">Held accounts that disagree</h3>
                <ul className="ledger-list">
                  {report.account_mismatches.map((row, index) => (
                    <li className="ledger-row" key={row.user_id ?? index}>
                      <div>
                        <strong>{row.roll_no ?? 'Unknown account'}</strong>
                        <p className="field__hint">
                          expected {formatPaise(row.expected_held_paise)}, ledger holds{' '}
                          {formatPaise(row.actual_held_paise)}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </>
            ) : null}
          </>
        ) : null}
      </section>
    </div>
  );
}
