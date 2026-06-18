import { useState, type FormEvent } from 'react';
import { ArrowRight, LockKeyhole, Network } from 'lucide-react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';

export default function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const { user, loading, login, register } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState(''); const [password, setPassword] = useState(''); const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  if (!loading && user) return <Navigate to="/" replace />;
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError('');
    try { await (mode === 'login' ? login : register)(email, password); navigate('/'); }
    catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  };
  return <main className="auth-page"><div className="auth-glow" /><section className="auth-intro"><div className="brand"><span className="brand-mark"><Network size={24} /></span><span>Lattice<span>URL</span></span></div><span className="eyebrow">DISTRIBUTED LINK INFRASTRUCTURE</span><h1>Every link.<br /><em>Every signal.</em></h1><p>Resilient redirects, atomic traffic controls and durable analytics—in one observable control plane.</p><div className="auth-features"><span>Redis-backed token buckets</span><span>At-least-once analytics</span><span>PostgreSQL source of truth</span></div></section><section className="auth-card"><div className="auth-icon"><LockKeyhole size={23} /></div><span className="eyebrow">{mode === 'login' ? 'WELCOME BACK' : 'CREATE YOUR WORKSPACE'}</span><h2>{mode === 'login' ? 'Access the control plane' : 'Start building with Lattice'}</h2><p>{mode === 'login' ? 'Sign in to manage your distributed links.' : 'Your links and analytics stay scoped to your account.'}</p><form onSubmit={submit}><div className="field"><label htmlFor="email">Email address</label><input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" /></div><div className="field"><label htmlFor="password">Password</label><input id="password" type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} minLength={mode === 'register' ? 12 : 1} required value={password} onChange={(e) => setPassword(e.target.value)} placeholder={mode === 'register' ? 'At least 12 characters' : 'Your password'} /></div>{error && <div className="form-error" role="alert">{error}</div>}<button className="button primary" disabled={busy}>{busy ? 'Authenticating…' : mode === 'login' ? 'Sign in' : 'Create account'}<ArrowRight size={17} /></button></form><p className="auth-switch">{mode === 'login' ? 'New to LatticeURL?' : 'Already have an account?'} <Link to={mode === 'login' ? '/register' : '/login'}>{mode === 'login' ? 'Create an account' : 'Sign in'}</Link></p></section></main>;
}
