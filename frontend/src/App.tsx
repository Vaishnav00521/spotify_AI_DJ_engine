import { Link, Route, Routes } from "react-router";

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
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
