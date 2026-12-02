import { formatPercent } from "@/lib/format";
import type { Sentiment } from "@/lib/api";
import { SENTIMENTS } from "@/lib/stats";
import styles from "./SentimentMix.module.css";

interface Props {
  counts: Record<Sentiment, number>;
  /** "full" adds labels under each segment; "mini" is the bar alone. */
  variant?: "full" | "mini";
}

/** Part-to-whole bar: positive, neutral, negative, always in that order. */
export default function SentimentMix({ counts, variant = "full" }: Props) {
  const total = SENTIMENTS.reduce((sum, s) => sum + counts[s], 0);
  const present = SENTIMENTS.filter((s) => counts[s] > 0);
  const summary = SENTIMENTS.map((s) => `${s} ${counts[s]} (${formatPercent(counts[s], total)})`).join(", ");

  return (
    <div className={styles[variant]}>
      <div className={styles.bar} role="img" aria-label={`Sentiment mix: ${summary}`}>
        {present.map((s) => (
          <span
            key={s}
            className={styles.segment}
            data-sentiment={s}
            style={{ flexGrow: counts[s] }}
            title={`${s}: ${counts[s]} (${formatPercent(counts[s], total)})`}
          />
        ))}
      </div>
      {variant === "full" && (
        <dl className={styles.legend}>
          {SENTIMENTS.map((s) => (
            <div key={s} className={styles.item}>
              <dt>
                <span className="swatch" data-sentiment={s} />
                {s}
              </dt>
              <dd>
                <span className={styles.share}>{formatPercent(counts[s], total)}</span>
                <span className="faint num">{counts[s]}</span>
              </dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
