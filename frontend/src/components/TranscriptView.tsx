"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useEffect, useMemo, useState } from "react";
import {
  api,
  ApiError,
  errorMessage,
  isAnalyzed,
  type AnalyzedStatement,
  type TranscriptSummary,
} from "@/lib/api";
import { describeScore, formatDateTime, formatPercent, formatScore, plural } from "@/lib/format";
import { bySpeaker, rank, sentimentCounts, topFocusAreas } from "@/lib/stats";
import RankedBars from "./charts/RankedBars";
import SentimentTimeline from "./charts/SentimentTimeline";
import SpeakerBreakdown from "./charts/SpeakerBreakdown";
import SentimentMix from "./SentimentMix";
import StatementsTable from "./StatementsTable";
import StatusBadge from "./StatusBadge";
import styles from "./TranscriptView.module.css";

const POLL_MS = 1200;
const MIN_SENTENCES_FOR_STANDOUT = 5;

export default function TranscriptView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [transcript, setTranscript] = useState<TranscriptSummary | null>(null);
  const [statements, setStatements] = useState<AnalyzedStatement[] | null>(null);
  const [error, setError] = useState<{ message: string; notFound: boolean } | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [reloads, setReloads] = useState(0);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function poll() {
      try {
        const latest = await api.getTranscript(id);
        if (cancelled) return;
        setTranscript(latest);
        if (latest.status === "done") {
          const rows = await api.getStatements(id);
          if (!cancelled && isAnalyzed(rows)) setStatements(rows);
        } else if (latest.status !== "failed") {
          timer = setTimeout(poll, POLL_MS);
        }
      } catch (err) {
        if (cancelled) return;
        setError({
          message: errorMessage(err),
          notFound: err instanceof ApiError && err.status === 404,
        });
      }
    }

    void poll();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [id, reloads]);

  async function retry() {
    setActionError(null);
    try {
      setTranscript(await api.retry(id));
      setReloads((n) => n + 1);
    } catch (err) {
      setActionError(errorMessage(err));
    }
  }

  async function remove() {
    if (!transcript || !window.confirm(`Delete “${transcript.title}”? This can't be undone.`)) return;
    setDeleting(true);
    try {
      await api.deleteTranscript(id);
      router.push("/");
    } catch (err) {
      setActionError(errorMessage(err));
      setDeleting(false);
    }
  }

  if (error) {
    return (
      <div className="page">
        <BackLink />
        <div className={styles.message}>
          <h1>{error.notFound ? "Transcript not found" : "Couldn't load this transcript"}</h1>
          <p className="muted">
            {error.notFound
              ? "It may have been deleted, or the link is wrong."
              : error.message}
          </p>
        </div>
      </div>
    );
  }

  if (!transcript) return <TranscriptSkeleton />;

  return (
    <div className="page">
      <BackLink />
      <header className={styles.header}>
        <div className={styles.titleBlock}>
          <h1>{transcript.title}</h1>
          <p className={styles.meta}>
            <span className="mono">{transcript.filename}</span>
            <span>Added {formatDateTime(transcript.created_at)}</span>
            <span>{plural(transcript.statement_count, "sentence")}</span>
          </p>
        </div>
        <div className={styles.actions}>
          {transcript.status === "done" && (
            <a className="button" href={api.exportUrl(id)} download>
              Download CSV
            </a>
          )}
          <button type="button" className="button button-danger" onClick={remove} disabled={deleting}>
            {deleting ? "Deleting…" : "Delete"}
          </button>
        </div>
      </header>

      {actionError && (
        <p className="alert" role="alert">
          {actionError}
        </p>
      )}

      {(transcript.status === "queued" || transcript.status === "processing") && (
        <Progress transcript={transcript} />
      )}

      {transcript.status === "failed" && (
        <div className={styles.failed}>
          <StatusBadge status="failed" />
          <p>{transcript.error ?? "Analysis failed."}</p>
          <button type="button" className="button" onClick={retry}>
            Try again
          </button>
        </div>
      )}

      {transcript.status === "done" && statements && (
        <Dashboard transcript={transcript} statements={statements} />
      )}
    </div>
  );
}

function BackLink() {
  return (
    <nav className={styles.back}>
      <Link href="/" className="link">
        ← All transcripts
      </Link>
    </nav>
  );
}

function Progress({ transcript }: { transcript: TranscriptSummary }) {
  const percent = Math.round(transcript.progress * 100);
  return (
    <section className={styles.progress} aria-live="polite">
      <div className={styles.progressHead}>
        <StatusBadge status={transcript.status} />
        <span className="muted">
          {transcript.status === "queued"
            ? "Waiting for the analysis worker"
            : `${transcript.stage ?? "Working"}…`}
        </span>
        <span className={`${styles.percent} num`}>{percent}%</span>
      </div>
      <div
        className={styles.track}
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        aria-label="Analysis progress"
      >
        <div className={styles.fill} style={{ width: `${percent}%` }} />
      </div>
      <p className="faint">
        Three models run over all {transcript.statement_count} sentences on a small free-tier CPU,
        so a long call can take up to half an hour. Keeping this page open keeps the server awake;
        the finished analysis also shows up in your history.
      </p>
    </section>
  );
}

function Dashboard({
  transcript,
  statements,
}: {
  transcript: TranscriptSummary;
  statements: AnalyzedStatement[];
}) {
  const counts = useMemo(() => sentimentCounts(statements), [statements]);
  const speakers = useMemo(() => bySpeaker(statements), [statements]);
  const emotions = useMemo(() => rank(statements.map((s) => s.emotion)), [statements]);
  const focusAreas = useMemo(() => topFocusAreas(statements, 12), [statements]);

  const total = statements.length;
  const net = transcript.net_sentiment ?? 0;
  const neutralEmotion = emotions.find((e) => e.label === "neutral")?.count ?? 0;
  const otherEmotions = emotions.filter((e) => e.label !== "neutral");
  const standout = [...speakers]
    .filter((s) => s.count >= MIN_SENTENCES_FOR_STANDOUT)
    .sort((a, b) => b.meanScore - a.meanScore)[0];

  return (
    <>
      <section className={styles.tiles} aria-label="Summary">
        <div className={styles.tile}>
          <span className="eyebrow">Net sentiment</span>
          <span className={styles.figure}>{formatScore(net)}</span>
          <span className="muted">{describeScore(net)}</span>
        </div>
        <div className={styles.tile}>
          <span className="eyebrow">Positive sentences</span>
          <span className={styles.figure}>{formatPercent(counts.Positive, total)}</span>
          <span className="muted">{plural(counts.Positive, "sentence")}</span>
        </div>
        <div className={styles.tile}>
          <span className="eyebrow">Negative sentences</span>
          <span className={styles.figure}>{formatPercent(counts.Negative, total)}</span>
          <span className="muted">{plural(counts.Negative, "sentence")}</span>
        </div>
        <div className={styles.tile}>
          <span className="eyebrow">Most upbeat speaker</span>
          {standout ? (
            <>
              <span className={styles.figureName}>{standout.speaker}</span>
              <span className="muted">
                {formatScore(standout.meanScore)} average over {standout.count} sentences
              </span>
            </>
          ) : (
            <span className="muted">No one spoke enough to compare</span>
          )}
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <h2>Sentiment mix</h2>
          <span className="section-note">Share of sentences by FinBERT label</span>
        </div>
        <SentimentMix counts={counts} />
      </section>

      <section className="section">
        <div className="section-head">
          <h2>Through the call</h2>
          <span className="section-note">Hover or use the arrow keys to read individual sentences</span>
        </div>
        <SentimentTimeline statements={statements} />
      </section>

      <section className="section">
        <div className="section-head">
          <h2>By speaker</h2>
          <span className="section-note">Average sentence score, most talkative first</span>
        </div>
        <SpeakerBreakdown speakers={speakers} />
      </section>

      <div className={styles.columns}>
        <section className="section">
          <div className="section-head">
            <h2>Emotion</h2>
          </div>
          {otherEmotions.length ? (
            <RankedBars items={otherEmotions} total={total} unit="sentences" capitalize />
          ) : (
            <p className="muted">Every sentence read as neutral.</p>
          )}
          <p className={styles.footnote}>
            Neutral isn&rsquo;t shown: {neutralEmotion} of {total} sentences (
            {formatPercent(neutralEmotion, total)}) carried no clear emotion.
          </p>
        </section>

        <section className="section">
          <div className="section-head">
            <h2>Focus areas</h2>
          </div>
          {focusAreas.length ? (
            <RankedBars items={focusAreas} total={total} unit="sentences" />
          ) : (
            <p className="muted">No organisations, products, figures or dates were found.</p>
          )}
          <p className={styles.footnote}>
            Organisations, products, places, amounts and dates picked out by spaCy, counted once
            per sentence.
          </p>
        </section>
      </div>

      <section className="section">
        <div className="section-head">
          <h2>Every sentence</h2>
        </div>
        <StatementsTable statements={statements} />
      </section>
    </>
  );
}

export function TranscriptSkeleton() {
  return (
    <div className="page" aria-busy="true">
      <div className={styles.back}>
        <span className={styles.skeletonLine} style={{ width: 110 }} />
      </div>
      <div className={styles.header}>
        <div className={styles.titleBlock}>
          <span className={styles.skeletonTitle} />
          <span className={styles.skeletonLine} style={{ width: 320 }} />
        </div>
      </div>
      <span className="visually-hidden">Loading transcript…</span>
    </div>
  );
}
