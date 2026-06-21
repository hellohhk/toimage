import { Navigate, createBrowserRouter } from 'react-router-dom';
import { GuestOnly, RequireAuth } from './guards';
import AuditLogsPage from '../pages/audit-logs/AuditLogsPage';
import AdminsPage from '../pages/admins/AdminsPage';
import AnnouncementsPage from '../pages/announcements/AnnouncementsPage';
import AssetsPage from '../pages/assets/AssetsPage';
import ConfigsPage from '../pages/configs/ConfigsPage';
import DashboardPage from '../pages/dashboard/DashboardPage';
import FeatureCreditConfigsPage from '../pages/feature-credit-configs/FeatureCreditConfigsPage';
import JobsPage from '../pages/jobs/JobsPage';
import LoginPage from '../pages/login/LoginPage';
import PaymentsPage from '../pages/payments/PaymentsPage';
import ProductsPage from '../pages/products/ProductsPage';
import RedeemCodesPage from '../pages/redeem-codes/RedeemCodesPage';
import RolesPage from '../pages/roles/RolesPage';
import StylesPage from '../pages/styles/StylesPage';
import UsersPage from '../pages/users/UsersPage';
export const router = createBrowserRouter([
  {
    element: <GuestOnly />,
    children: [{ path: '/login', element: <LoginPage /> }],
  },
  {
    path: '/',
    element: <RequireAuth />,
    children: [
      { index: true, element: <Navigate to="/dashboard" replace /> },
      { path: 'dashboard', element: <DashboardPage /> },
      { path: 'users', element: <UsersPage /> },
      { path: 'jobs', element: <JobsPage /> },
      { path: 'assets', element: <AssetsPage /> },
      { path: 'payments', element: <PaymentsPage /> },
      { path: 'products', element: <ProductsPage /> },
      { path: 'redeem-codes', element: <RedeemCodesPage /> },
      { path: 'styles', element: <StylesPage /> },
      { path: 'feature-credit-configs', element: <FeatureCreditConfigsPage /> },
      { path: 'configs', element: <ConfigsPage /> },
      { path: 'announcements', element: <AnnouncementsPage /> },
      { path: 'admins', element: <AdminsPage /> },
      { path: 'roles', element: <RolesPage /> },
      { path: 'audit-logs', element: <AuditLogsPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/dashboard" replace /> },
]);
