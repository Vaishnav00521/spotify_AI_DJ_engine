import { Link, Route, Routes, useLocation } from "react-router";

import RequireAuth from "./components/RequireAuth";
import { Backdrop } from "./motion/Backdrop";
import { LogoMark } from "./motion/LogoMark";
import { MotionProvider } from "./motion/MotionProvider";
import { SuccessFlash } from "./motion/SuccessFlash";
import { ToastHost } from "./motion/ToastHost";
import { TopProgress } from "./motion/TopProgress";
import { useBeatSource } from "./motion/beat";
import { variantForPath } from "./motion/variants";
import { moodKey } from "./room/ui/mood";
import { useRoom } from "./room/store";
import { AuthLayout, LoginPage, RegisterPage } from "./pages/AuthPages";
import AdminPage from "./pages/AdminPage";
import AnalyticsPage from "./pages/AnalyticsPage";
import DashboardPage from "./pages/DashboardPage";
import JoinPage from "./pages/JoinPage";
import LoungePage from "./pages/LoungePage";

function NotFound() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center gap-4 px-5">
      <LogoMark size={48} idle={false} skip />
      <h1 className="font-display text-3xl">Page not found</h1>
      <Link to="/" className="text-violet underline">
        Back to the start
      </Link>
    </main>
  );
}

export function clashLean(tallies: Record<string, number> | undefined, candidates: string[] | undefined): number {
  const [left, right] = candidates ?? [];
  if (!left || !right || !tallies) return 0;
  const a = tallies[left] ?? 0;
  const b = tallies[right] ?? 0;
  return a + b === 0 ? 0 : (b - a) / (a + b);
}

function Scenery() {
  const { pathname } = useLocation();
  const inLounge = pathname.startsWith("/lounge/");
  const beat = useBeatSource();
  const score = useRoom((s) => s.sentiment.rollingScore);
  const clash = useRoom((s) => s.soundclash);
  const loaded = useRoom((s) => s.loaded);
  const battleOpen = inLounge && (clash?.status === "open" || clash?.status === "tie");
  if (!inLounge || !loaded) return <Backdrop variant={variantForPath(pathname)} />;
  if (battleOpen) return <Backdrop variant="clash" lean={clashLean(clash?.tallies, clash?.candidateTrackIds)} />;
  return <Backdrop variant="room" beat={beat} mood={moodKey(score)} />;
}

export default function App() {
  return (
    <MotionProvider>
      <Scenery />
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
