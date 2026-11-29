import { NavLink } from 'react-router-dom';

const TABS = [
  { to: '/admin', label: 'Overview', end: true },
  { to: '/admin/users', label: 'Users', end: false },
  { to: '/admin/audit', label: 'Audit log', end: false },
  { to: '/admin/disputes', label: 'Disputes', end: false },
];

/** One row of links shared by every administrator page. */
export function AdminTabs() {
  return (
    <nav className="chip-row" aria-label="Administration">
      {TABS.map((tab) => (
        <NavLink
          key={tab.to}
          to={tab.to}
          end={tab.end}
          className={({ isActive }) => `chip${isActive ? ' chip--active' : ''}`}
        >
          {tab.label}
        </NavLink>
      ))}
    </nav>
  );
}
