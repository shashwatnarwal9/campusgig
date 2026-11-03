import { Outlet } from 'react-router-dom';

import { useAuth } from '../hooks/useAuth';
import { NotFoundPage } from '../pages/NotFoundPage';

/** UX only: the API refuses every admin endpoint to non-administrators anyway. */
export function AdminRoute() {
  const { user } = useAuth();
  return user?.role === 'ADMIN' ? <Outlet /> : <NotFoundPage />;
}
