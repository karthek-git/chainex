export const euros = (value: number): string =>
  `${Math.round(value).toLocaleString("en-GB")} €`;

export const signedEuros = (value: number): string =>
  `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(Math.round(value)).toLocaleString("en-GB")} €`;

export const percent = (part: number, whole: number): string => {
  if (!whole) return "0.0%";
  const value = ((part - whole) / whole) * 100;
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(1)}%`;
};

export const time = (iso: string): string => iso.replace("T", " ").slice(0, 16);
