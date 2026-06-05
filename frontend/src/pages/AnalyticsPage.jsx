import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import AnalyticsLookupForm from "../components/AnalyticsLookupForm";
import AnalyticsSummary from "../components/AnalyticsSummary";
import { getAnalytics, extractErrorMessage } from "../services/api";

export default function AnalyticsPage() {
  const { shortCode } = useParams();
  const navigate = useNavigate();

  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (!shortCode) {
      setData(null);
      setError(null);
      return;
    }

    let cancelled = false;
    setIsLoading(true);
    setError(null);

    getAnalytics(shortCode)
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((err) => {
        if (!cancelled) {
          setData(null);
          setError(extractErrorMessage(err));
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [shortCode]);

  function handleLookup(code) {
    navigate(`/analytics/${encodeURIComponent(code)}`);
  }

  return (
    <>
      <h1 className="page-title">Analytics</h1>
      <p className="page-subtitle">Look up click stats for any short code.</p>

      <div className="card">
        <AnalyticsLookupForm initialValue={shortCode || ""} onLookup={handleLookup} isLoading={isLoading} />
      </div>

      {error && <div className="error-banner mt-md">{error}</div>}
      {isLoading && !error && <p className="loading-text mt-md">Loading…</p>}
      {data && !isLoading && <AnalyticsSummary data={data} />}
    </>
  );
}
