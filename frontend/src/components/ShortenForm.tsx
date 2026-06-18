import { useState, type FormEvent } from 'react';
import { ArrowUpRight, CalendarClock, Link2, LoaderCircle, Sparkles } from 'lucide-react';
import { Link } from 'react-router-dom';
import { ApiError, api } from '../lib/api';
import type { CreateUrlInput, ShortUrl } from '../lib/types';
import { CopyButton } from './UI';

export default function ShortenForm({ compact = false, onCreated }: { compact?: boolean; onCreated?: (url: ShortUrl) => void }) {
  const [original, setOriginal] = useState('');
  const [alias, setAlias] = useState('');
  const [preset, setPreset] = useState('never');
  const [customExpiry, setCustomExpiry] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<ShortUrl | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError(''); setResult(null);
    let expires: string | undefined;
    if (preset === 'custom' && customExpiry) expires = new Date(customExpiry).toISOString();
    else if (preset !== 'never') expires = new Date(Date.now() + Number(preset) * 3600_000).toISOString();
    const payload: CreateUrlInput = { original_url: original.trim() };
    if (alias.trim()) payload.custom_alias = alias.trim();
    if (expires) payload.expires_at = expires;
    try {
      const created = await api<ShortUrl>('/api/v1/urls', { method: 'POST', body: JSON.stringify(payload) });
      setResult(created); setOriginal(''); setAlias(''); onCreated?.(created);
    } catch (reason) {
      const error = reason as ApiError;
      setError(error.retryAfter ? `${error.message} Retry in ${error.retryAfter}s.` : error.message);
    } finally { setBusy(false); }
  };

  return <div className={compact ? 'shorten-module compact' : 'shorten-module'}>
    <form onSubmit={submit} className="shorten-form">
      <div className="field full"><label htmlFor={compact ? 'quick-url' : 'long-url'}>Destination URL</label><div className="input-with-icon"><Link2 size={18} /><input id={compact ? 'quick-url' : 'long-url'} type="url" required maxLength={2048} value={original} onChange={(e) => setOriginal(e.target.value)} placeholder="https://your-long-url.com/path" /></div></div>
      <div className="form-grid">
        <div className="field"><label htmlFor={compact ? 'quick-alias' : 'alias'}>Custom alias <span>optional</span></label><input id={compact ? 'quick-alias' : 'alias'} value={alias} onChange={(e) => setAlias(e.target.value)} pattern="[A-Za-z0-9_-]{3,32}" placeholder="my-link" /></div>
        <div className="field"><label htmlFor={compact ? 'quick-expiry' : 'expiry'}>Expiration</label><select id={compact ? 'quick-expiry' : 'expiry'} value={preset} onChange={(e) => setPreset(e.target.value)}><option value="never">Never expire</option><option value="1">In 1 hour</option><option value="24">In 24 hours</option><option value="168">In 7 days</option><option value="720">In 30 days</option><option value="custom">Custom date</option></select></div>
      </div>
      {preset === 'custom' && <div className="field"><label htmlFor="custom-expiry">Expiration date and time</label><input id="custom-expiry" type="datetime-local" required value={customExpiry} onChange={(e) => setCustomExpiry(e.target.value)} /></div>}
      {error && <div className="form-error" role="alert">{error}</div>}
      <button className="button primary generate" disabled={busy} type="submit">{busy ? <LoaderCircle className="spin" size={18} /> : <Sparkles size={18} />}{busy ? 'Generating…' : 'Generate short link'}<ArrowUpRight size={17} /></button>
    </form>
    {result && <div className="created-result" role="status"><div><span className="eyebrow">LINK DEPLOYED</span><a href={result.short_url} target="_blank" rel="noreferrer">{result.short_url}</a><p>{result.original_url}</p></div><div className="result-actions"><CopyButton value={result.short_url} /><Link className="button ghost small" to={`/analytics/${result.short_code}`}>View analytics</Link></div></div>}
    {!compact && <div className="form-note"><CalendarClock size={15} /> Expiration is enforced on both Redis cache hits and PostgreSQL lookups.</div>}
  </div>;
}
