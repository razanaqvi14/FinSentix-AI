"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, errorMessage, type TranscriptSummary } from "@/lib/api";
import { formatDate, formatScore } from "@/lib/format";
import SentimentMix from "./SentimentMix";
import StatusBadge from "./StatusBadge";
import styles from "./TranscriptHistory.module.css";

const POLL_MS = 2500;

export default function TranscriptHistory() {
  const [transcripts, setTranscripts] = useState<TranscriptSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);

  const anyRunning = transcripts?.some((t) => t.status === "queued" || t.status === "processing");

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function load() {
      try {
        const list = await api.listTranscripts();
        if (cancelled) return;
        setTranscripts(list);
        setError(null);
        if (list.some((t) => t.status === "queued" || t.status === "processing")) {
          timer = setTimeout(load, POLL_MS);
        }
      } catch (err) {
        if (!cancelled) setError(errorMessage(err));
      }
    }

    void load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [anyRunning]);

  async function remove(transcript: TranscriptSummary) {
    if (!window.confirm(`Delete “${transcript.title}”? This can't be undone.`)) return;
    setDeleting(transcript.id);
    try {
      await api.deleteTranscript(transcript.id);
      setTranscripts((list) => list?.filter((t) => t.id !== transcript.id) ?? null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDeleting(null);
    }
  }

  return (
    <section className="section" aria-labelledby="history-heading">
      <div className="section-head">
        <h2 id="history-heading">Analysed transcripts</h2>
        {transcripts && transcripts.length > 0 && (
          <span className="section-note num">{transcripts.length} total</span>
        )}
      </div>

      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}

      {transcripts === null && !error && <p className="faint">Loading…</p>}

      {transcripts?.length === 0 && (
        <p className={styles.empty}>
          Nothing here yet. Upload a transcript above, or run the Apple sample to see what the
          analysis looks like.
        </p>
      )}

      {transcripts && transcripts.length > 0 && (
        <div className={styles.scroller}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">Transcript</th>
                <th scope="col">Added</th>
                <th scope="col" className={styles.right}>
                  Sentences
                </th>
                <th scope="col">Sentiment mix</th>
                <th scope="col" className={styles.right}>
                  Net score
                </th>
                <th scope="col">
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {transcripts.map((t) => (
                <tr key={t.id}>
                  <td className={styles.titleCell}>
                    <Link href={`/transcripts/${t.id}`} className={styles.title}>
                      {t.title}
                    </Link>
                    <span className={styles.filename}>{t.filename}</span>
                  </td>
                  <td className="muted num">{formatDate(t.created_at)}</td>
                  <td className={`${styles.right} num`}>{t.statement_count}</td>
                  <td>
                    {t.status === "done" ? (
                      <SentimentMix
                        variant="mini"
                        counts={{
                          Positive: t.positive_count,
                          Neutral: t.neutral_count,
                          Negative: t.negative_count,
                        }}
                      />
                    ) : (
                      <StatusBadge status={t.status} progress={t.progress} />
                    )}
                  </td>
                  <td className={`${styles.right} num`}>
                    {t.net_sentiment === null ? (
                      <span className="faint">—</span>
                    ) : (
                      formatScore(t.net_sentiment)
                    )}
                  </td>
                  <td className={styles.right}>
                    <button
                      type="button"
                      className={styles.delete}
                      onClick={() => remove(t)}
                      disabled={deleting === t.id}
                      aria-label={`Delete ${t.title}`}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
