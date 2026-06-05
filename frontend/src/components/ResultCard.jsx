import { useState } from "react";
import { Link } from "react-router-dom";

export default function ResultCard({ result }) {
  const [copyState, setCopyState] = useState("idle"); // idle | copied | failed

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(result.short_url);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
    setTimeout(() => setCopyState("idle"), 1500);
  }

  const copyLabel = { idle: "Copy", copied: "Copied!", failed: "Couldn't copy" }[copyState];

  return (
    <div className="card">
      <p className="result-label">Your short link</p>
      <div className="result-short-url">
        <a href={result.short_url} target="_blank" rel="noreferrer">
          {result.short_url}
        </a>
        <button type="button" className="btn btn-secondary" onClick={handleCopy}>
          {copyLabel}
        </button>
      </div>

      <div className="result-meta">
        <span className="original-url" title={result.original_url}>
          → {result.original_url}
        </span>
        <span>Created {new Date(result.created_at).toLocaleString()}</span>
        {result.expires_at && <span>Expires {new Date(result.expires_at).toLocaleString()}</span>}
      </div>

      <div className="result-footer">
        <Link to={`/analytics/${result.short_code}`}>View click analytics →</Link>
      </div>
    </div>
  );
}
