"use client";

import { useRouter } from "next/navigation";
import { useId, useState } from "react";
import { api, errorMessage } from "@/lib/api";
import styles from "./UploadPanel.module.css";

type Busy = "upload" | "sample" | null;

export default function UploadPanel() {
  const router = useRouter();
  const inputId = useId();
  const [busy, setBusy] = useState<Busy>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);

  async function start(kind: Exclude<Busy, null>, run: () => ReturnType<typeof api.analyzeSample>) {
    setBusy(kind);
    setError(null);
    try {
      const transcript = await run();
      router.push(`/transcripts/${transcript.id}`);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(null);
    }
  }

  function handleFile(file: File | undefined) {
    if (!file) return;
    setFileName(file.name);
    if (!file.name.toLowerCase().endsWith(".docx")) {
      setError("That isn't a Word document. Upload a .docx file.");
      return;
    }
    void start("upload", () => api.uploadTranscript(file));
  }

  return (
    <div className={styles.panel}>
      <label
        htmlFor={inputId}
        className={styles.dropzone}
        data-dragging={dragging || undefined}
        data-busy={busy === "upload" || undefined}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          handleFile(event.dataTransfer.files[0]);
        }}
      >
        <input
          id={inputId}
          type="file"
          accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          className="visually-hidden"
          disabled={busy !== null}
          onChange={(event) => {
            handleFile(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
        <span className={styles.icon} aria-hidden>
          <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.5">
            <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z" />
            <path d="M14 3v5h5M12 18v-6M9.5 14.5 12 12l2.5 2.5" />
          </svg>
        </span>
        {busy === "upload" ? (
          <span className={styles.primary}>Reading {fileName}…</span>
        ) : (
          <span className={styles.primary}>
            Drop a transcript here, or <span className={styles.browse}>choose a file</span>
          </span>
        )}
        <span className={styles.secondary}>Word document (.docx), up to 10 MB</span>
      </label>

      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}

      <div className={styles.sampleRow}>
        <span className="muted">No transcript to hand?</span>
        <button
          type="button"
          className="button button-quiet"
          disabled={busy !== null}
          onClick={() => start("sample", api.analyzeSample)}
        >
          {busy === "sample" ? "Starting…" : "Analyze Apple’s Q1 2025 call"}
        </button>
      </div>

      <details className={styles.format}>
        <summary>What layout does the transcript need?</summary>
        <div className={styles.formatBody}>
          <p>
            The parser expects the common transcript layout used by sites like Seeking Alpha:
          </p>
          <pre className={styles.example}>{`Company Participants
Tim Cook - Chief Executive Officer
Kevan Parekh - Chief Financial Officer

Conference Call Participants
Erik Woodring - Morgan Stanley

Tim Cook
Thank you. Good afternoon, everyone…`}</pre>
          <p>
            Each speaker&rsquo;s name sits on its own line before what they said. Lines from
            the operator are picked up automatically.{" "}
            <a href={api.sampleUrl} className="link">
              Download the sample
            </a>{" "}
            to see a complete example.
          </p>
        </div>
      </details>
    </div>
  );
}
