import { Spin } from 'antd';
import { useEffect } from 'react';
import { RouterProvider } from 'react-router-dom';
import { authService } from './services/auth';
import { useAuthStore } from './store/authStore';
import { router } from './routes';

export default function App() {
  const token = useAuthStore((state) => state.token);
  const admin = useAuthStore((state) => state.admin);
  const isRestoring = useAuthStore((state) => state.isRestoring);
  const setAdmin = useAuthStore((state) => state.setAdmin);
  const setRestoring = useAuthStore((state) => state.setRestoring);
  const clearSession = useAuthStore((state) => state.clearSession);

  useEffect(() => {
    if (!token || admin) {
      setRestoring(false);
      return;
    }

    let ignore = false;

    const restoreSession = async () => {
      setRestoring(true);
      try {
        const profile = await authService.me();
        if (!ignore) setAdmin(profile);
      } catch {
        if (!ignore) clearSession();
      } finally {
        if (!ignore) setRestoring(false);
      }
    };

    void restoreSession();

    return () => {
      ignore = true;
    };
  }, [admin, clearSession, setAdmin, setRestoring, token]);

  if (isRestoring) {
    return (
      <div className="app-loading">
        <Spin size="large" description="正在恢复登录状态" />
      </div>
    );
  }

  return <RouterProvider router={router} />;
}
