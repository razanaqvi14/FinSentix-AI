import type { Status } from "@/lib/api";
import styles from "./StatusBadge.module.css";

const LABELS: Record<Status, string> = {
  queued: "Queued",
  processing: "Analysing",
  done: "Done",
  failed: "Failed",
};

export default function StatusBadge({ status, progress }: { status: Status; progress?: number }) {
  return (
    <span className={styles.badge} data-status={status}>
      <span className={styles.dot} aria-hidden />
      {LABELS[status]}
      {status === "processing" && progress !== undefined && (
        <span className="num"> {Math.round(progress * 100)}%</span>
      )}
    </span>
  );
}
