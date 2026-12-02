const MINUS = "−";

/** +0.31 / −0.12 / 0.00 — a real minus sign so columns line up. */
export function formatScore(value: number, digits = 2) {
  const rounded = value.toFixed(digits);
  if (Number(rounded) === 0) return (0).toFixed(digits);
  return value > 0 ? `+${rounded}` : `${MINUS}${rounded.slice(1)}`;
}

export function formatPercent(part: number, whole: number) {
  if (whole === 0) return "0%";
  const value = (part / whole) * 100;
  return `${value < 10 && value > 0 ? value.toFixed(1) : Math.round(value)}%`;
}

const dateFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
});

const dateTimeFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDate(iso: string) {
  return dateFormat.format(new Date(iso));
}

export function formatDateTime(iso: string) {
  return dateTimeFormat.format(new Date(iso));
}

/** How a net score reads in words. Thresholds match FinBERT's typical spread. */
export function describeScore(value: number) {
  if (value >= 0.25) return "Clearly positive";
  if (value >= 0.08) return "Leans positive";
  if (value > -0.08) return "Balanced";
  if (value > -0.25) return "Leans negative";
  return "Clearly negative";
}

export function plural(count: number, one: string, many = `${one}s`) {
  return `${count.toLocaleString("en-GB")} ${count === 1 ? one : many}`;
}

export function truncate(text: string, length: number) {
  return text.length <= length ? text : `${text.slice(0, length - 1).trimEnd()}…`;
}
