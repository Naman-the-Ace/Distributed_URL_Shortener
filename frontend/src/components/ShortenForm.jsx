import { useState } from "react";

export default function ShortenForm({ onSubmit, isSubmitting }) {
  const [originalUrl, setOriginalUrl] = useState("");
  const [customAlias, setCustomAlias] = useState("");

  function handleSubmit(event) {
    event.preventDefault();
    onSubmit({ originalUrl: originalUrl.trim(), customAlias: customAlias.trim() });
  }

  return (
    <form onSubmit={handleSubmit}>
      <div className="field">
        <label htmlFor="original-url">Long URL</label>
        <input
          id="original-url"
          type="url"
          required
          placeholder="https://example.com/some/very/long/path"
          value={originalUrl}
          onChange={(event) => setOriginalUrl(event.target.value)}
        />
      </div>

      <div className="field">
        <label htmlFor="custom-alias">Custom alias (optional)</label>
        <input
          id="custom-alias"
          type="text"
          placeholder="my-link"
          pattern="[A-Za-z0-9_\-]{3,32}"
          title="3-32 characters: letters, digits, - or _"
          value={customAlias}
          onChange={(event) => setCustomAlias(event.target.value)}
        />
        <p className="field-hint">3-32 characters: letters, digits, - or _</p>
      </div>

      <div className="form-actions">
        <button type="submit" className="btn btn-primary" disabled={isSubmitting}>
          {isSubmitting ? "Shortening…" : "Shorten"}
        </button>
      </div>
    </form>
  );
}
