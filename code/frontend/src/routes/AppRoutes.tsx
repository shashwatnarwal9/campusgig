import { Navigate, Route, Routes } from 'react-router-dom';

import { AppLayout } from '../layouts/AppLayout';
import { AdminAuditPage } from '../pages/AdminAuditPage';
import { AdminDisputePage } from '../pages/AdminDisputePage';
import { AdminDisputesPage } from '../pages/AdminDisputesPage';
import { AdminOverviewPage } from '../pages/AdminOverviewPage';
import { AdminUsersPage } from '../pages/AdminUsersPage';
import { AppliedGigsPage } from '../pages/AppliedGigsPage';
import { ContractDetailsPage } from '../pages/ContractDetailsPage';
import { ContractsPage } from '../pages/ContractsPage';
import { GigDetailsPage } from '../pages/GigDetailsPage';
import { GigsPage } from '../pages/GigsPage';
import { LoginPage } from '../pages/LoginPage';
import { MyGigsPage } from '../pages/MyGigsPage';
import { NotFoundPage } from '../pages/NotFoundPage';
import { ProfilePage } from '../pages/ProfilePage';
import { SignupPage } from '../pages/SignupPage';
import { WalletPage } from '../pages/WalletPage';
import { AdminRoute } from './AdminRoute';
import { GuestRoute } from './GuestRoute';
import { ProtectedRoute } from './ProtectedRoute';

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/gigs" replace />} />
      {/* /dashboard was the old name for the gigs board; keep the link working. */}
      <Route path="/dashboard" element={<Navigate to="/gigs" replace />} />

      <Route element={<GuestRoute />}>
        <Route path="/signup" element={<SignupPage />} />
        <Route path="/login" element={<LoginPage />} />
      </Route>

      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route path="/gigs" element={<GigsPage />} />
          <Route path="/my-gigs" element={<MyGigsPage />} />
          <Route path="/my-gigs/:gigId" element={<GigDetailsPage />} />
          <Route path="/gigs/:gigId" element={<GigDetailsPage />} />
          <Route path="/applied" element={<AppliedGigsPage />} />
          <Route path="/contracts" element={<ContractsPage />} />
          <Route path="/contracts/:contractId" element={<ContractDetailsPage />} />
          <Route path="/wallet" element={<WalletPage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route element={<AdminRoute />}>
            <Route path="/admin" element={<AdminOverviewPage />} />
            <Route path="/admin/users" element={<AdminUsersPage />} />
            <Route path="/admin/audit" element={<AdminAuditPage />} />
            <Route path="/admin/disputes" element={<AdminDisputesPage />} />
            <Route path="/admin/disputes/:disputeId" element={<AdminDisputePage />} />
          </Route>
        </Route>
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
