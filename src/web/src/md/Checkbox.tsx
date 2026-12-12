import { useEffect, useRef } from "react";

export function Checkbox({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  const ref = useRef<HTMLElement & { checked: boolean }>(null);
  const latest = useRef(onChange);
  latest.current = onChange;
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const change = () => latest.current(element.checked);
    element.addEventListener("change", change);
    return () => element.removeEventListener("change", change);
  }, []);
  useEffect(() => { if (ref.current && ref.current.checked !== checked) ref.current.checked = checked; }, [checked]);
  return <label className="row" style={{ cursor: "pointer" }}><md-checkbox ref={ref} touch-target="wrapper" /> {label}</label>;
}
