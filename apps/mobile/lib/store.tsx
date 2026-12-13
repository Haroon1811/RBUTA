import AsyncStorage from '@react-native-async-storage/async-storage';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type PropsWithChildren } from 'react';

import {
  setApiBase,
  type OfficialCurriculumUpdate,
  type OfficialCurriculumUpdateFeed,
} from './api';
import { INITIAL_CASH, type PaperState } from './paper';

const STORAGE_KEY = 'rbuta.local.v1';

export type JournalEntry = {
  id: string;
  createdAt: string;
  symbol: string;
  side: 'long' | 'short';
  entry: number;
  stop: number;
  target: number;
  exit: number | null;
  setup: string;
  emotion: string;
  lesson: string;
};

export type QuizResult = { correct: number; total: number; at: string };

export type Goal = {
  id: string;
  name: string;
  target: number;
  saved: number;
  monthly: number;
  annualRate: number;
};

export type LocalState = {
  completedLessons: Record<string, string>;
  quizResults: Record<string, QuizResult>;
  paper: PaperState;
  journal: JournalEntry[];
  goals: Goal[];
  activityDays: string[];
  apiUrl: string;
  curriculumUpdates: OfficialCurriculumUpdate[];
  curriculumUpdatesSyncedAt: string | null;
  curriculumUpdateSources: OfficialCurriculumUpdateFeed['sources'];
};

export const defaultState = (): LocalState => ({
  completedLessons: {},
  quizResults: {},
  paper: { cash: INITIAL_CASH, day: 0, positions: {}, orders: [], trades: [] },
  journal: [],
  goals: [],
  activityDays: [],
  apiUrl: process.env.EXPO_PUBLIC_API_URL ?? '',
  curriculumUpdates: [],
  curriculumUpdatesSyncedAt: null,
  curriculumUpdateSources: [],
});

type StoreValue = {
  state: LocalState;
  ready: boolean;
  update: (mutate: (previous: LocalState) => LocalState) => void;
  setCurriculumUpdates: (
    updates: OfficialCurriculumUpdate[],
    syncedAt: string | null,
    sources: OfficialCurriculumUpdateFeed['sources'],
  ) => void;
  reset: () => void;
};

const StoreContext = createContext<StoreValue | null>(null);

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

export function StoreProvider({ children }: PropsWithChildren) {
  const [state, setState] = useState<LocalState>(defaultState);
  const [ready, setReady] = useState(false);
  const loaded = useRef(false);

  useEffect(() => {
    AsyncStorage.getItem(STORAGE_KEY)
      .then((raw) => {
        if (!raw) return;
        const stored = { ...defaultState(), ...(JSON.parse(raw) as Partial<LocalState>) };
        setApiBase(stored.apiUrl);
        setState(stored);
      })
      .catch(() => undefined)
      .finally(() => {
        loaded.current = true;
        setReady(true);
      });
  }, []);

  useEffect(() => {
    if (loaded.current) AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(state)).catch(() => undefined);
  }, [state]);

  const update = useCallback((mutate: (previous: LocalState) => LocalState) => {
    setState((previous) => {
      const next = mutate(previous);
      const day = today();
      return next.activityDays.includes(day) ? next : { ...next, activityDays: [...next.activityDays, day].slice(-400) };
    });
  }, []);

  const reset = useCallback(() => setState(defaultState()), []);
  const setCurriculumUpdates = useCallback((
    updates: OfficialCurriculumUpdate[],
    syncedAt: string | null,
    sources: OfficialCurriculumUpdateFeed['sources'],
  ) => {
    setState((previous) => ({
      ...previous,
      curriculumUpdates: updates,
      curriculumUpdatesSyncedAt: syncedAt,
      curriculumUpdateSources: sources,
    }));
  }, []);

  const value = useMemo(
    () => ({ state, ready, update, setCurriculumUpdates, reset }),
    [state, ready, update, setCurriculumUpdates, reset],
  );
  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}

export function useStore(): StoreValue {
  const value = useContext(StoreContext);
  if (!value) throw new Error('useStore must be used within StoreProvider.');
  return value;
}

export function currentStreak(days: string[]): number {
  const set = new Set(days);
  let streak = 0;
  const cursor = new Date();
  if (!set.has(cursor.toISOString().slice(0, 10))) cursor.setDate(cursor.getDate() - 1);
  while (set.has(cursor.toISOString().slice(0, 10))) {
    streak += 1;
    cursor.setDate(cursor.getDate() - 1);
  }
  return streak;
}
