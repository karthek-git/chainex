import type { DetailedHTMLProps, HTMLAttributes } from "react";

type El = DetailedHTMLProps<HTMLAttributes<HTMLElement>, HTMLElement> & Record<string, unknown>;

declare module "react/jsx-runtime" {
  namespace JSX {
    interface IntrinsicElements {
      "md-filled-button": El; "md-filled-tonal-button": El; "md-outlined-button": El; "md-text-button": El;
      "md-icon-button": El; "md-filled-icon-button": El; "md-icon": El; "md-outlined-text-field": El; "md-chip-set": El; "md-filter-chip": El;
      "md-switch": El; "md-linear-progress": El; "md-circular-progress": El; "md-divider": El; "md-dialog": El;
      "md-outlined-select": El; "md-select-option": El; "md-checkbox": El; "md-suggestion-chip": El; "md-input-chip": El;
    }
  }
}
