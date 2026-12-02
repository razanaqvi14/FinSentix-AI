import type { AnalyzedStatement, Sentiment } from "./api";

export const SENTIMENTS: Sentiment[] = ["Positive", "Neutral", "Negative"];

export interface SpeakerStats {
  speaker: string;
  role: string;
  count: number;
  meanScore: number;
  positive: number;
  negative: number;
}

export interface Ranked {
  label: string;
  count: number;
}

export function mean(values: number[]) {
  return values.length ? values.reduce((sum, v) => sum + v, 0) / values.length : 0;
}

/** Centred moving average; the window shrinks at the edges instead of padding. */
export function rollingMean(values: number[], window: number) {
  const half = Math.floor(window / 2);
  return values.map((_, i) => {
    const start = Math.max(0, i - half);
    const end = Math.min(values.length, i + half + 1);
    return mean(values.slice(start, end));
  });
}

export function sentimentCounts(statements: AnalyzedStatement[]) {
  const counts: Record<Sentiment, number> = { Positive: 0, Neutral: 0, Negative: 0 };
  for (const s of statements) counts[s.sentiment] += 1;
  return counts;
}

export function bySpeaker(statements: AnalyzedStatement[]): SpeakerStats[] {
  const groups = new Map<string, AnalyzedStatement[]>();
  for (const s of statements) {
    const list = groups.get(s.speaker) ?? [];
    list.push(s);
    groups.set(s.speaker, list);
  }
  return [...groups.entries()]
    .map(([speaker, list]) => ({
      speaker,
      role: list[0].role,
      count: list.length,
      meanScore: mean(list.map((s) => s.score)),
      positive: list.filter((s) => s.sentiment === "Positive").length,
      negative: list.filter((s) => s.sentiment === "Negative").length,
    }))
    .sort((a, b) => b.count - a.count);
}

export function rank(labels: string[], limit?: number): Ranked[] {
  const counts = new Map<string, number>();
  for (const label of labels) counts.set(label, (counts.get(label) ?? 0) + 1);
  const ranked = [...counts.entries()]
    .map(([label, count]) => ({ label, count }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
  return limit ? ranked.slice(0, limit) : ranked;
}

/** Focus areas counted once per statement, case-insensitively. */
export function topFocusAreas(statements: AnalyzedStatement[], limit: number) {
  const display = new Map<string, string>();
  const keys: string[] = [];
  for (const s of statements) {
    const seen = new Set<string>();
    for (const area of s.focus_areas) {
      const key = area.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      if (!display.has(key)) display.set(key, area);
      keys.push(key);
    }
  }
  return rank(keys, limit).map((r) => ({ ...r, label: display.get(r.label) ?? r.label }));
}

/** Position of the first analyst statement, which is where Q&A starts. */
export function qaStartPosition(statements: AnalyzedStatement[]) {
  return statements.find((s) => s.role === "Analyst")?.position ?? null;
}
