import { motion } from 'framer-motion';
import { useEffect, useState } from 'react';

import { StatCard } from '../applications/StatCard';
import { statsApi } from '../../services/statsApi';
import type { PlatformStats } from '../../types/admin';

const number = new Intl.NumberFormat('en-IN');

/** Live platform totals, including the registered-user count, on the gigs board. */
export function PlatformStatsStrip() {
  const [stats, setStats] = useState<PlatformStats | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    statsApi
      .platform(controller.signal)
      // Decorative context, not the page's job: on failure the strip just stays hidden.
      .then(setStats)
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  if (!stats) return null;

  return (
    <motion.section
      className="stat-row stat-row--platform"
      aria-label="CampusGig in numbers"
      initial="hidden"
      animate="visible"
      variants={{ hidden: {}, visible: { transition: { staggerChildren: 0.05 } } }}
    >
      <StatCard
        label="Students on CampusGig"
        value={number.format(stats.registered_users)}
        note={stats.new_users_7d ? `+${number.format(stats.new_users_7d)} this week` : 'Registered'}
      />
      <StatCard
        label="Open gigs"
        value={number.format(stats.open_gigs)}
        note={`${number.format(stats.gigs_posted)} posted all time`}
      />
      <StatCard
        label="Contracts completed"
        value={number.format(stats.contracts_completed)}
        note={`${number.format(stats.contracts_live)} in progress`}
        tone="success"
      />
      <StatCard
        label="Average rating"
        value={stats.average_rating === null ? '—' : `★ ${stats.average_rating.toFixed(1)}`}
        note={`${number.format(stats.ratings)} rating${stats.ratings === 1 ? '' : 's'}`}
      />
    </motion.section>
  );
}
