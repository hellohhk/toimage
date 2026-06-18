import { Navigate } from 'react-router-dom';
import AdminLayout from '../layouts/AdminLayout';
import LoginLayout from '../layouts/LoginLayout';
import { useAuthStore } from '../store/authStore';

export function RequireAuth() {
  const isLoggedIn = useAuthStore((state) => state.isLoggedIn);
  if (!isLoggedIn) return <Navigate to="/login" replace />;
  return <AdminLayout />;
}

export function GuestOnly() {
  const isLoggedIn = useAuthStore((state) => state.isLoggedIn);
  if (isLoggedIn) return <Navigate to="/" replace />;
  return <LoginLayout />;
}