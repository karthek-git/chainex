import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../../api/client";
import type { BonusState } from "../../api/types";
import { useStore } from "../../state/store";

export type Step = "news" | "inquiries" | "replies";

/** The state of the two bonus tracks. The language steps take up to a minute, so each one reports that it is running. */
export function useBonus() {
  const { notify, state } = useStore();
  const [data, setData] = useState<BonusState | null>(null);
  const [running, setRunning] = useState<Step | null>(null);

  const load = useCallback(async () => {
    try { setData(await api.bonusState()); } catch { /* the next poll tries again */ }
  }, []);

  // The status of a candidate (open, reviewing, active) follows the planner's approvals, so reload when those change.
  useEffect(() => {
    void load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [load, state?.rules.length, state?.pending?.message]);

  const step = useCallback(async (name: Step, job: () => Promise<unknown>) => {
    setRunning(name);
    try {
      await job();
    } catch (e) {
      notify(e instanceof ApiError || e instanceof Error ? e.message : String(e));
    } finally {
      setRunning(null);
      await load();
    }
  }, [load, notify]);

  return {
    data, running,
    runNews: () => step("news", () => api.bonusNews()),
    runInquiries: () => step("inquiries", () => api.bonusInquiries()),
    runReplies: () => step("replies", () => api.bonusReplies()),
  };
}
