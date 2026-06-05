import { useState } from "react";
import ShortenForm from "../components/ShortenForm";
import ResultCard from "../components/ResultCard";
import { shortenUrl, extractErrorMessage } from "../services/api";

export default function ShortenPage() {
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit({ originalUrl, customAlias }) {
    setIsSubmitting(true);
    setError(null);
    try {
      const data = await shortenUrl({ originalUrl, customAlias: customAlias || undefined });
      setResult(data);
    } catch (err) {
      setResult(null);
      setError(extractErrorMessage(err));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <>
      <h1 className="page-title">Shorten a URL</h1>
      <p className="page-subtitle">Paste a long link, optionally pick your own alias.</p>

      <div className="card">
        {error && <div className="error-banner">{error}</div>}
        <ShortenForm onSubmit={handleSubmit} isSubmitting={isSubmitting} />
      </div>

      {result && <ResultCard result={result} />}
    </>
  );
}
