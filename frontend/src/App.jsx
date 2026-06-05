import { Routes, Route } from "react-router-dom";
import Navbar from "./components/Navbar";
import ShortenPage from "./pages/ShortenPage";
import AnalyticsPage from "./pages/AnalyticsPage";

function NotFound() {
  return (
    <>
      <h1 className="page-title">Page not found</h1>
      <p className="page-subtitle">There&rsquo;s nothing here.</p>
    </>
  );
}

export default function App() {
  return (
    <div className="app-shell">
      <Navbar />
      <main className="app-main">
        <Routes>
          <Route path="/" element={<ShortenPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/analytics/:shortCode" element={<AnalyticsPage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </div>
  );
}
