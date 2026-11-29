const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
});

const exactCurrency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
});

const fullDate =new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

export function formatBudget(value: string): string {
  const amount = Number(value);
  return Number.isNaN(amount) ? value : currency.format(amount);
}

/** Ledger amounts are whole paise; show them to the paisa. */
export function formatPaise(paise: number): string {
  return exactCurrency.format(paise / 100);
}

/**
 * Parse a rupee amount typed by a person ("1500", "1,500.5") into whole paise
 * without floating point. Returns null for anything that is not a positive
 * amount with at most two decimal places.
 */
export function rupeesToPaise(input: string): number | null {
  const match = /^(\d{1,7})(?:\.(\d{1,2}))?$/.exec(input.trim().replace(/,/g, ''));
  if (!match) return null;
  const paise = Number(match[1]) * 100 + Number((match[2] ?? '').padEnd(2, '0'));
  return paise > 0 ? paise : null;
}

export function formatDate(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : fullDate.format(date);
}

export function formatRelativeDays(iso: string): string {
  const target = new Date(iso).getTime();
  if (Number.isNaN(target)) return iso;
  const days = Math.round((target - Date.now()) / 86_400_000);
  if (days < 0) return `${Math.abs(days)}d overdue`;
  if (days === 0) return 'due today';
  if (days === 1) return 'due tomorrow';
  return `${days}d left`;
}

export function formatPostedAgo(iso: string): string {
  const posted = new Date(iso).getTime();
  if (Number.isNaN(posted)) return iso;
  const hours = Math.round((Date.now() - posted) / 3_600_000);
  if (hours < 1) return 'just now';
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? 'yesterday' : `${days} days ago`;
}

const GIG_STATE_LABELS: Record<string, string> = {
  OPEN: 'Open',
  CLOSED: 'Awarded',
  WITHDRAWN: 'Withdrawn',
  TAKEN_DOWN: 'Taken down',
};

export function formatGigState(state: string): string {
  return GIG_STATE_LABELS[state] ?? state;
}

export function formatCategory(category: string): string {
  return category
    .toLowerCase()
    .split('_')
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(' ');
}
