import { Link, Route, Routes, useLocation } from "react-router";

import RequireAuth from "./components/RequireAuth";
import { Backdrop } from "./motion/Backdrop";
import { MotionProvider } from "./motion/MotionProvider";
import { SuccessFlash } from "./motion/SuccessFlash";
import { ToastHost } from "./motion/ToastHost";
import { TopProgress } from "./motion/TopProgress";
import { variantForPath } from "./motion/variants";
import { AuthLayout, LoginPage, RegisterPage } from "./pages/AuthPages";
import AdminPage from "./pages/AdminPage";
import AnalyticsPage from "./pages/AnalyticsPage";
import DashboardPage from "./pages/DashboardPage";
import JoinPage from "./pages/JoinPage";
import LoungePage from "./pages/LoungePage";

function NotFound() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-4 px-5">
      <h1 className="font-display text-3xl">Page not found</h1>
      <Link to="/" className="text-violet underline">
        Back to the start
      </Link>
    </main>
  );
}

export default function App() {
  const { pathname } = useLocation();
  return (
    <MotionProvider>
      <Backdrop variant={variantForPath(pathname)} />
      <TopProgress />
      <SuccessFlash />
      <ToastHost />
      <div className="relative z-10">
        <Routes>
          <Route element={<AuthLayout />}>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
          </Route>
          <Route element={<RequireAuth />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/join/:code" element={<JoinPage />} />
            <Route path="/lounge/:id" element={<LoungePage />} />
            <Route path="/lounges/:id/analytics" element={<AnalyticsPage />} />
            <Route path="/admin" element={<AdminPage />} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Routes>
      </div>
    </MotionProvider>
  );
}
