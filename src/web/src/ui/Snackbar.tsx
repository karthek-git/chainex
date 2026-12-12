import { useEffect } from "react";

export function Snackbar({ message, onClose }: { message: string | null; onClose: () => void }) {
  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(onClose, 6000);
    return () => clearTimeout(timer);
  }, [message, onClose]);
  if (!message) return null;
  return (
    <div className="snackbar" role="status">
      <span>{message}</span>
      <md-text-button onClick={onClose}>Close</md-text-button>
    </div>
  );
}
