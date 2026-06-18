import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api } from '../lib/api';
import type { User } from '../lib/types';

interface AuthContextValue {
  user: User | null; loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}
const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    api<User>('/api/v1/auth/me').then(setUser).catch(() => setUser(null)).finally(() => setLoading(false));
    const expire = () => setUser(null);
    window.addEventListener('auth:unauthorized', expire);
    return () => window.removeEventListener('auth:unauthorized', expire);
  }, []);
  const login = useCallback(async (email: string, password: string) => { setUser(await api<User>('/api/v1/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) })); }, []);
  const register = useCallback(async (email: string, password: string) => { setUser(await api<User>('/api/v1/auth/register', { method: 'POST', body: JSON.stringify({ email, password }) })); }, []);
  const logout = useCallback(async () => { await api<void>('/api/v1/auth/logout', { method: 'POST' }); setUser(null); }, []);
  const value = useMemo(() => ({ user, loading, login, register, logout }), [user, loading, login, register, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// Context provider and hook intentionally share one module.
// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used within AuthProvider');
  return value;
}
