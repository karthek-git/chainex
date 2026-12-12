import { useEffect, useRef } from "react";

/** An M3 input chip whose only action is to remove itself (an attached file). */
export function InputChip({ label, onRemove }: { label: string; onRemove: () => void }) {
  const ref = useRef<HTMLElement>(null);
  const latest = useRef(onRemove);
  latest.current = onRemove;
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const remove = () => latest.current();
    element.addEventListener("remove", remove);
    return () => element.removeEventListener("remove", remove);
  }, []);
  return <md-input-chip ref={ref} label={label} remove-only />;
}
