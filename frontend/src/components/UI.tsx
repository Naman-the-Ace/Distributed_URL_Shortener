import { useEffect, useState, type ReactNode } from 'react';
import { AlertCircle, Check, CheckCircle2, Copy, LoaderCircle, X } from 'lucide-react';
import type { ToastTone } from '../lib/toast';

export function Loading({ label = 'Loading live data' }: { label?: string }) { return <div className="loading" role="status"><LoaderCircle className="spin" size={20} />{label}</div>; }
export function ErrorState({ message, retry }: { message: string; retry?: () => void }) { return <div className="state error-state" role="alert"><AlertCircle size={22} /><div><strong>Something went wrong</strong><p>{message}</p>{retry && <button className="button secondary small" onClick={retry}>Try again</button>}</div></div>; }
export function EmptyState({ icon, title, children }: { icon?: ReactNode; title: string; children: ReactNode }) { return <div className="state empty-state">{icon}<h3>{title}</h3><p>{children}</p></div>; }
export function StatusBadge({ value }: { value: string }) { return <span className={`badge ${value.toLowerCase()}`}><span className="status-dot" />{value}</span>; }
export function StatCard({ label, value, icon, accent = 'cyan' }: { label: string; value: number | string; icon: ReactNode; accent?: string }) { return <article className={`stat-card ${accent}`}><div className="stat-icon">{icon}</div><div><span>{label}</span><strong>{typeof value === 'number' ? new Intl.NumberFormat().format(value) : value}</strong></div></article>; }

export function CopyButton({ value, label = 'Copy' }: { value: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  };
  return <button className="button secondary small" onClick={copy} aria-label={`${label} short URL`}>{copied ? <Check size={15} /> : <Copy size={15} />}{copied ? 'Copied' : label}</button>;
}

interface Toast { id: number; message: string; tone: ToastTone }
export function ToastHost() {
  const [toasts, setToasts] = useState<Toast[]>([]);
  useEffect(() => {
    const handler = (event: Event) => {
      const detail = (event as CustomEvent<{ message: string; tone: ToastTone }>).detail;
      const id = Date.now() + Math.random();
      setToasts((items) => [...items, { id, ...detail }]);
      window.setTimeout(() => setToasts((items) => items.filter((item) => item.id !== id)), 4000);
    };
    window.addEventListener('app:toast', handler);
    return () => window.removeEventListener('app:toast', handler);
  }, []);
  return <div className="toast-region" aria-live="polite">{toasts.map((toast) => <div className={`toast ${toast.tone}`} key={toast.id}>{toast.tone === 'success' ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}<span>{toast.message}</span><button aria-label="Dismiss notification" onClick={() => setToasts((items) => items.filter((item) => item.id !== toast.id))}><X size={15} /></button></div>)}</div>;
}

export function ConfirmDialog({ title, description, onCancel, onConfirm, busy }: { title: string; description: string; onCancel: () => void; onConfirm: () => void; busy?: boolean }) {
  return <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onCancel(); }}><div className="modal" role="dialog" aria-modal="true" aria-labelledby="confirm-title"><h2 id="confirm-title">{title}</h2><p>{description}</p><div className="modal-actions"><button className="button secondary" onClick={onCancel}>Cancel</button><button className="button danger" disabled={busy} onClick={onConfirm}>{busy ? 'Deactivating…' : 'Deactivate link'}</button></div></div></div>;
}
