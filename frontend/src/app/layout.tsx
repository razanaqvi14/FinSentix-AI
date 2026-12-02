import type { Metadata } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import Link from "next/link";
import "./globals.css";
import styles from "./layout.module.css";

const plexSans = IBM_Plex_Sans({
  variable: "--font-plex-sans",
  subsets: ["latin"],
  weight: ["400", "500", "600"],
});

const plexMono = IBM_Plex_Mono({
  variable: "--font-plex-mono",
  subsets: ["latin"],
  weight: ["400", "500"],
});

export const metadata: Metadata = {
  title: {
    default: "FinSentix AI",
    template: "%s · FinSentix AI",
  },
  description:
    "Sentence-level sentiment, emotion and focus areas for earnings call transcripts.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${plexSans.variable} ${plexMono.variable}`}>
      <body>
        <header className={styles.masthead}>
          <div className={styles.inner}>
            <Link href="/" className={styles.wordmark}>
              FinSentix<span>AI</span>
            </Link>
            <nav className={styles.nav} aria-label="Main">
              <a href="/api/sample.docx" className="link">
                Sample transcript
              </a>
            </nav>
          </div>
        </header>
        <main>{children}</main>
        <footer className={styles.footer}>
          <div className={styles.inner}>
            <span>
              Sentiment by FinBERT · emotions by DistilRoBERTa · entities by spaCy
            </span>
            <span>
              Made by{" "}
              <a
                href="https://github.com/razanaqvi14"
                className="link"
                target="_blank"
                rel="noreferrer"
              >
                Ali Raza
              </a>
            </span>
          </div>
        </footer>
      </body>
    </html>
  );
}
