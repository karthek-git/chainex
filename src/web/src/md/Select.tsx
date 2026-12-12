import { useEffect, useRef, type ReactNode } from "react";

/** <md-outlined-select> with a plain value/onChange interface. Options are [value, label] pairs. */
export function Select({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: [string, ReactNode][] }) {
  const ref = useRef<HTMLElement & { value: string }>(null);
  const latest = useRef(onChange);
  latest.current = onChange;
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const change = () => latest.current(element.value);
    element.addEventListener("change", change);
    return () => element.removeEventListener("change", change);
  }, []);
  useEffect(() => { if (ref.current && ref.current.value !== value) ref.current.value = value; }, [value, options.length]);
  return (
    <md-outlined-select ref={ref} label={label} style={{ minWidth: 180 }}>
      {options.map(([v, text]) => (
        <md-select-option key={v} value={v} selected={v === value || undefined}><div slot="headline">{text}</div></md-select-option>
      ))}
    </md-outlined-select>
  );
}
