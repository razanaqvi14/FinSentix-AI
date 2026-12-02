import type { Metadata } from "next";
import { Suspense } from "react";
import TranscriptView, { TranscriptSkeleton } from "@/components/TranscriptView";

export const metadata: Metadata = {
  title: "Transcript",
};

// The id is only known at request time, so the view sits behind Suspense and
// the static shell (header, skeleton) is served straight away.
export default function TranscriptPage({ params }: PageProps<"/transcripts/[id]">) {
  return (
    <Suspense fallback={<TranscriptSkeleton />}>
      <TranscriptView params={params} />
    </Suspense>
  );
}
