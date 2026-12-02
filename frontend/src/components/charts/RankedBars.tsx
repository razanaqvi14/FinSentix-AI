import { formatPercent } from "@/lib/format";
import type { Ranked } from "@/lib/stats";
import styles from "./RankedBars.module.css";

interface Props {
  items: Ranked[];
  /** Denominator for the percentage shown in each row's tooltip. */
  total: number;
  unit: string;
  /** Title-case the labels (for lowercase model labels like "joy"). */
  capitalize?: boolean;
}

/** One series, so one colour: bar length carries the value. */
export default function RankedBars({ items, total, unit, capitalize = false }: Props) {
  const max = Math.max(...items.map((i) => i.count), 1);
  return (
    <ul className={`${styles.list} ${capitalize ? styles.capitalize : ""}`}>
      {items.map((item) => (
        <li
          key={item.label}
          className={styles.row}
          title={`${item.label}: ${item.count} ${unit} (${formatPercent(item.count, total)})`}
        >
          <span className={styles.label}>{item.label}</span>
          <span className={styles.track}>
            <span className={styles.bar} style={{ width: `${(item.count / max) * 100}%` }} />
          </span>
          <span className={`${styles.count} num`}>{item.count}</span>
        </li>
      ))}
    </ul>
  );
}
