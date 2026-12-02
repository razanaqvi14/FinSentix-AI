"use client";

import { useDeferredValue, useMemo, useState } from "react";
import type { AnalyzedStatement, Sentiment } from "@/lib/api";
import { formatPercent, formatScore } from "@/lib/format";
import { SENTIMENTS } from "@/lib/stats";
import styles from "./StatementsTable.module.css";

type Order = "call" | "positive" | "negative";

const ALL = "all";

export default function StatementsTable({ statements }: { statements: AnalyzedStatement[] }) {
  const [query, setQuery] = useState("");
  const [speaker, setSpeaker] = useState(ALL);
  const [sentiment, setSentiment] = useState<Sentiment | typeof ALL>(ALL);
  const [emotion, setEmotion] = useState(ALL);
  const [order, setOrder] = useState<Order>("call");
  const deferredQuery = useDeferredValue(query);

  const speakers = useMemo(() => [...new Set(statements.map((s) => s.speaker))], [statements]);
  const emotions = useMemo(() => [...new Set(statements.map((s) => s.emotion))].sort(), [statements]);

  const rows = useMemo(() => {
    const needle = deferredQuery.trim().toLowerCase();
    const filtered = statements.filter(
      (s) =>
        (speaker === ALL || s.speaker === speaker) &&
        (sentiment === ALL || s.sentiment === sentiment) &&
        (emotion === ALL || s.emotion === emotion) &&
        (!needle ||
          s.text.toLowerCase().includes(needle) ||
          s.focus_areas.some((a) => a.toLowerCase().includes(needle))),
    );
    if (order === "positive") return [...filtered].sort((a, b) => b.score - a.score);
    if (order === "negative") return [...filtered].sort((a, b) => a.score - b.score);
    return filtered;
  }, [statements, deferredQuery, speaker, sentiment, emotion, order]);

  const filtersActive = query || speaker !== ALL || sentiment !== ALL || emotion !== ALL;

  function reset() {
    setQuery("");
    setSpeaker(ALL);
    setSentiment(ALL);
    setEmotion(ALL);
  }

  return (
    <div>
      <div className={styles.filters} role="search">
        <label className={styles.search}>
          <span className="visually-hidden">Search statements</span>
          <input
            type="search"
            placeholder="Search text or focus areas"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>

        <div className={styles.segmented} role="radiogroup" aria-label="Sentiment">
          {([ALL, ...SENTIMENTS] as const).map((value) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={sentiment === value}
              onClick={() => setSentiment(value)}
            >
              {value !== ALL && <span className="swatch" data-sentiment={value} />}
              {value === ALL ? "All" : value}
            </button>
          ))}
        </div>

        <label className={styles.select}>
          <span className="visually-hidden">Speaker</span>
          <select value={speaker} onChange={(event) => setSpeaker(event.target.value)}>
            <option value={ALL}>All speakers</option>
            {speakers.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>

        <label className={styles.select}>
          <span className="visually-hidden">Emotion</span>
          <select value={emotion} onChange={(event) => setEmotion(event.target.value)}>
            <option value={ALL}>All emotions</option>
            {emotions.map((name) => (
              <option key={name} value={name}>
                {name[0].toUpperCase() + name.slice(1)}
              </option>
            ))}
          </select>
        </label>

        <label className={styles.select}>
          <span className="visually-hidden">Order</span>
          <select value={order} onChange={(event) => setOrder(event.target.value as Order)}>
            <option value="call">In call order</option>
            <option value="positive">Most positive first</option>
            <option value="negative">Most negative first</option>
          </select>
        </label>
      </div>

      <p className={styles.count} aria-live="polite">
        Showing <span className="num">{rows.length}</span> of{" "}
        <span className="num">{statements.length}</span> sentences
        {filtersActive && (
          <>
            {" · "}
            <button type="button" className={styles.reset} onClick={reset}>
              Clear filters
            </button>
          </>
        )}
      </p>

      <div className={styles.scroller}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col" className={styles.right}>#</th>
              <th scope="col">Speaker</th>
              <th scope="col">Statement</th>
              <th scope="col">Sentiment</th>
              <th scope="col" className={styles.right}>Score</th>
              <th scope="col">Emotion</th>
              <th scope="col">Focus areas</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.id}>
                <td className={`${styles.right} ${styles.index} num`}>{s.position + 1}</td>
                <td className={styles.speaker}>
                  <span>{s.speaker}</span>
                  <span className={styles.role}>{s.role}</span>
                </td>
                <td className={styles.text}>{s.text}</td>
                <td>
                  <span className={styles.sentiment}>
                    <span className="swatch" data-sentiment={s.sentiment} />
                    {s.sentiment}
                  </span>
                  <span className={styles.confidence}>{formatPercent(s.confidence, 1)} sure</span>
                </td>
                <td className={`${styles.right} ${styles.score} num`} data-sign={Math.sign(Number(s.score.toFixed(2)))}>
                  {formatScore(s.score)}
                </td>
                <td className={styles.emotion}>{s.emotion}</td>
                <td className={styles.focus}>
                  {s.focus_areas.length ? s.focus_areas.join(", ") : <span className="faint">—</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <p className={styles.none}>No sentences match these filters.</p>}
      </div>
    </div>
  );
}
