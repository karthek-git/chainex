import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, readFile } from "../api/client";
import type { AppState, Reply } from "../api/types";

export interface Store {
  state: AppState | null;
  error: string | null;
  working: boolean;
  notice: string | null;
  sending: string | null;
  send: (text: string, files: File[]) => Promise<void>;
  approve: () => Promise<void>;
  reject: () => Promise<void>;
  reset: () => Promise<void>;
  /** Review a rule that the system found (bonus tracks): it becomes the pending proposal in the workspace. */
  review: (id: string) => Promise<void>;
  notify: (message: string) => void;
  refresh: () => Promise<void>;
  dismissNotice: () => void;
}

const Context = createContext<Store | null>(null);

export function useStore(): Store {
  const store = useContext(Context);
  if (!store) throw new Error("StoreProvider is missing");
  return store;
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AppState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [working, setWorking] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [sending, setSending] = useState<string | null>(null);
  const alive = useRef(true);

  const refresh = useCallback(async () => {
    try {
      const next = await api.state();
      if (alive.current) { setState(next); setError(null); }
    } catch (e) {
      if (alive.current) setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  // Poll: the state answers while a plan is being calculated, so the progress and the elapsed time stay current.
  useEffect(() => {
    alive.current = true;
    refresh();
    const timer = setInterval(refresh, working ? 1000 : 4000);
    return () => { alive.current = false; clearInterval(timer); };
  }, [refresh, working]);

  const run = useCallback(async <T,>(job: () => Promise<T>): Promise<T | null> => {
    setWorking(true);
    try {
      return await job();
    } catch (e) {
      setNotice(e instanceof Error ? e.message : String(e));
      return null;
    } finally {
      setWorking(false);
      await refresh();
    }
  }, [refresh]);

  const store = useMemo<Store>(() => ({
    state, error, working, notice, sending,
    send: async (text, files) => {
      setSending(text);
      await run(async () => api.message(text, await Promise.all(files.map(readFile))) as Promise<Reply>);
      setSending(null);
    },
    approve: async () => { await run(() => api.approve()); setNotice("Rule approved and active."); },
    reject: async () => { await run(() => api.reject()); },
    reset: async () => { await run(() => api.reset()); setNotice("Everything was reset."); },
    review: async (id) => {
      setSending(`Review the rule ${id}`);
      const reply = await run(() => api.bonusReview(id));
      setSending(null);
      if (reply) {
        setNotice(reply.type === "proposal" ? "Proposal ready: check the plan and approve it." : "No proposal was possible. The chat tells you why.");
        location.hash = "workspace";
      }
    },
    notify: setNotice,
    refresh,
    dismissNotice: () => setNotice(null),
  }), [state, error, working, notice, sending, run, refresh]);

  return <Context.Provider value={store}>{children}</Context.Provider>;
}
