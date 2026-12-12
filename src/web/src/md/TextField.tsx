import { useEffect, useRef } from "react";

interface Props {
  label: string; value: string; onChange: (value: string) => void; onSubmit?: () => void;
  rows?: number; disabled?: boolean; placeholder?: string; multiline?: boolean;
}

/** Wrapper around <md-outlined-text-field>: events go through a ref so React and the web component agree. */
export function TextField({ label, value, onChange, onSubmit, rows = 3, disabled, placeholder, multiline = true }: Props) {
  const ref = useRef<HTMLElement & { value: string }>(null);
  const latest = useRef({ onChange, onSubmit });
  latest.current = { onChange, onSubmit };

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const input = () => latest.current.onChange(element.value);
    const key = (event: Event) => {
      const e = event as KeyboardEvent;
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); latest.current.onSubmit?.(); }
    };
    element.addEventListener("input", input);
    element.addEventListener("keydown", key);
    return () => { element.removeEventListener("input", input); element.removeEventListener("keydown", key); };
  }, []);

  useEffect(() => { if (ref.current && ref.current.value !== value) ref.current.value = value; }, [value]);

  return <md-outlined-text-field ref={ref} type={multiline ? "textarea" : "text"} label={label} rows={multiline ? rows : undefined} disabled={disabled || undefined} placeholder={placeholder} />;
}
