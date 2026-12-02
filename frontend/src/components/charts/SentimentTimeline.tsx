"use client";

import { useMemo, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { AnalyzedStatement } from "@/lib/api";
import { formatScore, truncate } from "@/lib/format";
import { qaStartPosition, rollingMean } from "@/lib/stats";
import { useElementWidth } from "@/lib/useElementWidth";
import styles from "./SentimentTimeline.module.css";

const HEIGHT = 260;
const MARGIN = { top: 22, right: 12, bottom: 30, left: 40 };
const WINDOW = 15;
const Y_TICKS = [1, 0.5, 0, -0.5, -1];

function niceStep(rough: number) {
  const steps = [10, 20, 25, 50, 100, 200, 250, 500];
  return steps.find((s) => s >= rough) ?? 1000;
}

function tickLabel(value: number) {
  return value === 0 ? "0" : formatScore(value, 1);
}

export default function SentimentTimeline({ statements }: { statements: AnalyzedStatement[] }) {
  const { ref, width } = useElementWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);

  const smooth = useMemo(
    () => rollingMean(statements.map((s) => s.score), WINDOW),
    [statements],
  );
  const qaPosition = qaStartPosition(statements);
  const qaIndex = qaPosition === null ? -1 : statements.findIndex((s) => s.position === qaPosition);

  const n = statements.length;
  const innerWidth = Math.max(0, width - MARGIN.left - MARGIN.right);
  const innerHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const x = (i: number) => MARGIN.left + (n <= 1 ? innerWidth / 2 : (i / (n - 1)) * innerWidth);
  const y = (v: number) => MARGIN.top + ((1 - v) / 2) * innerHeight;

  const step = niceStep(n / 7);
  const xTicks = Array.from({ length: Math.floor((n - 1) / step) + 1 }, (_, k) => k * step);

  const path = smooth.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");

  function indexAt(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const fraction = (event.clientX - box.left - MARGIN.left) / Math.max(1, innerWidth);
    return Math.min(n - 1, Math.max(0, Math.round(fraction * (n - 1))));
  }

  function onKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    const moves: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1, PageDown: 10, PageUp: -10 };
    if (event.key === "Escape") return setActive(null);
    if (event.key === "Home") return setActive(0);
    if (event.key === "End") return setActive(n - 1);
    if (!(event.key in moves)) return;
    event.preventDefault();
    setActive((current) => Math.min(n - 1, Math.max(0, (current ?? -1) + moves[event.key])));
  }

  const current = active === null ? null : statements[active];
  const tooltipOnLeft = active !== null && x(active) > width / 2;

  return (
    <figure className={styles.figure}>
      <div ref={ref} className={styles.plot}>
        {width > 0 && (
          <svg
            width={width}
            height={HEIGHT}
            role="img"
            aria-label={`Sentiment through the call, ${n} sentences. Use the arrow keys to step through sentences.`}
            tabIndex={0}
            onPointerMove={(event) => setActive(indexAt(event))}
            onPointerLeave={() => setActive(null)}
            onKeyDown={onKeyDown}
            onBlur={() => setActive(null)}
          >
            {Y_TICKS.map((v) => (
              <g key={v}>
                <line
                  x1={MARGIN.left}
                  x2={width - MARGIN.right}
                  y1={y(v)}
                  y2={y(v)}
                  className={v === 0 ? styles.baseline : styles.grid}
                />
                <text x={MARGIN.left - 8} y={y(v)} className={styles.yTick}>
                  {tickLabel(v)}
                </text>
              </g>
            ))}

            {xTicks.map((i) => (
              <text key={i} x={x(i)} y={HEIGHT - 8} className={styles.xTick}>
                {i + 1}
              </text>
            ))}

            {qaIndex > 0 && (
              <g>
                <line x1={x(qaIndex)} x2={x(qaIndex)} y1={MARGIN.top - 8} y2={MARGIN.top + innerHeight} className={styles.marker} />
                <text x={x(qaIndex) + 6} y={MARGIN.top - 8} className={styles.markerLabel}>
                  Q&amp;A begins
                </text>
              </g>
            )}

            {statements.map((s, i) => (
              <circle
                key={s.id}
                cx={x(i)}
                cy={y(s.score)}
                r={2.25}
                className={styles.dot}
                data-sentiment={s.sentiment}
              />
            ))}

            <path d={path} className={styles.line} />

            {current && active !== null && (
              <g pointerEvents="none">
                <line x1={x(active)} x2={x(active)} y1={MARGIN.top} y2={MARGIN.top + innerHeight} className={styles.crosshair} />
                <circle cx={x(active)} cy={y(current.score)} r={4.5} className={styles.activeDot} data-sentiment={current.sentiment} />
                <circle cx={x(active)} cy={y(smooth[active])} r={3.5} className={styles.activeAvg} />
              </g>
            )}
          </svg>
        )}

        {current && active !== null && (
          <div
            className={styles.tooltip}
            style={{
              left: x(active),
              top: MARGIN.top,
              transform: tooltipOnLeft ? "translateX(calc(-100% - 12px))" : "translateX(12px)",
            }}
            role="status"
          >
            <p className={styles.tooltipHead}>
              <span className="num">#{active + 1}</span> · {current.speaker}
              <span className="faint"> · {current.role}</span>
            </p>
            <p className={styles.tooltipScores}>
              <span>
                <span className="swatch" data-sentiment={current.sentiment} /> {current.sentiment}{" "}
                <span className="num">{formatScore(current.score)}</span>
              </span>
              <span className="faint">
                avg <span className="num">{formatScore(smooth[active])}</span>
              </span>
            </p>
            <p className={styles.tooltipText}>{truncate(current.text, 180)}</p>
          </div>
        )}
      </div>

      <figcaption className={styles.caption}>
        <span>
          <span className={styles.legendDots} aria-hidden>
            <span className="swatch" data-sentiment="Positive" />
            <span className="swatch" data-sentiment="Neutral" />
            <span className="swatch" data-sentiment="Negative" />
          </span>
          Each dot is one sentence&rsquo;s score (positive minus negative probability)
        </span>
        <span>
          <span className={styles.legendLine} aria-hidden /> {WINDOW}-sentence moving average
        </span>
        <span className="faint">Horizontal axis: sentence number</span>
      </figcaption>
    </figure>
  );
}
