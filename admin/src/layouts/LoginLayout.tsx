import { Outlet } from 'react-router-dom';

export default function LoginLayout() {
  return (
    <main className="login-shell">
      <section className="login-hero">
        <div>
          <span className="brand-mark">IA</span>
          <h1>Image Agent Admin</h1>
          <p>面向运营、财务和管理员的统一后台入口。</p>
        </div>
      </section>
      <section className="login-panel">
        <Outlet />
      </section>
    </main>
  );
}