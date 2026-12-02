import { formatPercent, formatScore } from "@/lib/format";
import type { SpeakerStats } from "@/lib/stats";
import styles from "./SpeakerBreakdown.module.css";

/** Diverging bars: each speaker's average score, centred on zero. */
export default function SpeakerBreakdown({ speakers }: { speakers: SpeakerStats[] }) {
  const largest = Math.max(...speakers.map((s) => Math.abs(s.meanScore)), 0);
  // Round the scale up to the next 0.25 so the axis labels stay readable.
  const scale = Math.max(0.25, Math.ceil(largest * 4) / 4);

  return (
    <div className={styles.wrap}>
      <div className={styles.header} aria-hidden>
        <span>Speaker</span>
        <span className={styles.right}>Sentences</span>
        <span className={styles.axis}>
          <span>{formatScore(-scale)}</span>
          <span>0</span>
          <span>{formatScore(scale)}</span>
        </span>
        <span className={styles.right}>Avg score</span>
        <span className={styles.right}>Pos / Neg</span>
      </div>

      <ul className={styles.rows}>
        {speakers.map((s) => {
          const widthPct = (Math.abs(s.meanScore) / scale) * 50;
          const rounded = Number(s.meanScore.toFixed(2));
          const sentiment = rounded > 0 ? "Positive" : rounded < 0 ? "Negative" : "Neutral";
          return (
            <li key={s.speaker} className={styles.row}>
              <span className={styles.who}>
                <span className={styles.name}>{s.speaker}</span>
                <span className={styles.role}>{s.role}</span>
              </span>
              <span className={`${styles.right} num muted`}>{s.count}</span>
              <span className={styles.track} title={`${s.speaker}: average ${formatScore(s.meanScore)} over ${s.count} sentences`}>
                <span className={styles.zero} />
                <span
                  className={styles.bar}
                  data-sentiment={sentiment}
                  style={{
                    width: `${widthPct}%`,
                    left: s.meanScore >= 0 ? "50%" : `${50 - widthPct}%`,
                  }}
                />
              </span>
              <span className={`${styles.right} num`}>{formatScore(s.meanScore)}</span>
              <span className={`${styles.right} num muted`}>
                {formatPercent(s.positive, s.count)} / {formatPercent(s.negative, s.count)}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
