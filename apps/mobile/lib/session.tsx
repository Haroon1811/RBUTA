import { createContext, useContext, useState, type PropsWithChildren } from 'react';

import type { AuthResult } from './api';

type SessionContextValue = {
  session: AuthResult | null;
  setSession: (session: AuthResult | null) => void;
};

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: PropsWithChildren) {
  const [session, setSession] = useState<AuthResult | null>(null);
  return <SessionContext.Provider value={{ session, setSession }}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error('useSession must be used within SessionProvider.');
  return value;
}
