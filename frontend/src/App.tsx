import { Link, Route, Routes } from "react-router";

import RequireAuth from "./components/RequireAuth";
import { LoginPage, RegisterPage } from "./pages/AuthPages";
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
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<RequireAuth />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/join/:code" element={<JoinPage />} />
        <Route path="/lounge/:id" element={<LoungePage />} />
        <Route path="/lounges/:id/analytics" element={<AnalyticsPage />} />
        <Route path="/admin" element={<AdminPage />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
