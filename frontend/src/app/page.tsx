import TranscriptHistory from "@/components/TranscriptHistory";
import UploadPanel from "@/components/UploadPanel";
import styles from "./page.module.css";

export default function HomePage() {
  return (
    <div className="page">
      <section className={styles.intro}>
        <div className={styles.lede}>
          <p className="eyebrow">Earnings call analysis</p>
          <h1>See how a call actually sounded, sentence by sentence.</h1>
          <p className="muted">
            Upload a transcript and every sentence gets tagged with who said it, scored for
            sentiment with FinBERT, classified by emotion, and checked for the companies,
            figures and dates it mentions.
          </p>
        </div>
        <UploadPanel />
      </section>

      <TranscriptHistory />
    </div>
  );
}
