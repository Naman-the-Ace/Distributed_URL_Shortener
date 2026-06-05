import { useState } from "react";

export default function AnalyticsLookupForm({ initialValue = "", onLookup, isLoading }) {
  const [shortCode, setShortCode] = useState(initialValue);

  function handleSubmit(event) {
    event.preventDefault();
    const trimmed = shortCode.trim();
    if (trimmed) onLookup(trimmed);
  }

  return (
    <form className="lookup-form" onSubmit={handleSubmit}>
      <input
        type="text"
        placeholder="Enter a short code, e.g. aB3xQ1z"
        value={shortCode}
        onChange={(event) => setShortCode(event.target.value)}
        required
      />
      <button type="submit" className="btn btn-primary" disabled={isLoading}>
        {isLoading ? "Loading…" : "Look up"}
      </button>
    </form>
  );
}
