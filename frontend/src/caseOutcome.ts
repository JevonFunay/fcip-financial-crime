// The backend stores one closure reason per case. The decision outcome is carried as a
// leading tag in that reason, so the case decision is explicit without a schema change.
export type CaseOutcome = "NOT_SUSPICIOUS" | "REPORT";

export const OUTCOMES: { value: CaseOutcome; tag: string; label: string; help: string }[] = [
  { value: "NOT_SUSPICIOUS", tag: "[TIDAK TERBUKTI]", label: "Tidak terbukti mencurigakan", help: "Aktivitas dapat dijelaskan; pemeriksaan ditutup tanpa pelaporan." },
  { value: "REPORT", tag: "[LAPOR REGULATOR]", label: "Layak dilaporkan ke regulator", help: "Ada indikasi yang perlu dilaporkan; draf laporan dapat disiapkan dari berkas ini." },
];

export function composeReason(outcome: CaseOutcome, text: string): string {
  const tag = OUTCOMES.find((item) => item.value === outcome)!.tag;
  return `${tag} ${text.trim()}`;
}

export function parseReason(reason: string | null): { outcome: CaseOutcome | null; text: string } {
  if (!reason) return { outcome: null, text: "" };
  for (const item of OUTCOMES) {
    if (reason.startsWith(item.tag)) return { outcome: item.value, text: reason.slice(item.tag.length).trim() };
  }
  return { outcome: null, text: reason };
}
