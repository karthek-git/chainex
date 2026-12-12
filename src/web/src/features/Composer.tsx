import { useEffect, useRef, useState } from "react";
import { InputChip } from "../md/InputChip";

/** The message box with attachments. Enter sends, Shift+Enter starts a new line. */
export function Composer({ label, actionLabel, disabled, onSend }: {
  label: string; actionLabel: string; disabled: boolean;
  onSend: (text: string, files: File[]) => void | Promise<void>;
}) {
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const picker = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { const e = box.current; if (e) { e.style.height = "auto"; e.style.height = `${Math.min(e.scrollHeight, 200)}px`; } }, [text]);
  const ready = text.trim().length > 0 && !disabled;

  const finish = () => { setText(""); setFiles([]); if (picker.current) picker.current.value = ""; };
  const send = () => { if (ready) { const t = text.trim(), f = files; finish(); void onSend(t, f); } };

  return (
    <div className="composer-wrap">
      {files.length > 0 && (
        <div className="chips" aria-label="Attached files">
          {files.map((f, i) => <InputChip key={i} label={f.name} onRemove={() => setFiles(files.filter((_, j) => j !== i))} />)}
        </div>
      )}
      <div className={disabled ? "composer disabled" : "composer"}>
        <input ref={picker} type="file" multiple hidden accept=".txt,.eml,.csv,.pdf"
               onChange={(e) => setFiles([...files, ...Array.from(e.target.files ?? [])])} />
        <md-icon-button aria-label="Attach files (.txt, .eml, .csv, .pdf)" title="Attach files (.txt, .eml, .csv, .pdf)" onClick={() => picker.current?.click()}>
          <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M21 11.5l-8.6 8.6a5.5 5.5 0 0 1-7.8-7.8l9-9a3.7 3.7 0 0 1 5.2 5.2l-9 9a1.8 1.8 0 0 1-2.6-2.6l8.4-8.4" />
          </svg>
        </md-icon-button>
        <textarea ref={box} rows={1} value={text} placeholder={label} aria-label={label} disabled={disabled}
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
        <md-filled-icon-button aria-label={actionLabel} title={`${actionLabel} (Enter)`} disabled={!ready || undefined} onClick={send}>
          <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 19V5M5 12l7-7 7 7" />
          </svg>
        </md-filled-icon-button>
      </div>
    </div>
  );
}
