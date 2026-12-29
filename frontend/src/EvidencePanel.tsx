import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import type { EvidenceRow } from "./api";

// One draw can have both glucose tests, so the name says which is which.
const LAB_NAMES: Record<string, string> = {
  "4548-4": "HbA1c result",
  "2339-0": "Glucose result, blood",
  "2345-7": "Glucose result, serum or plasma",
};

function plainName(row: EvidenceRow): string {
  if (row.table === "observations") {
    return LAB_NAMES[row.code] ?? row.description;
  }
  return row.description.replace(/ \((?:disorder|finding|procedure|physical object)\)$/, "");
}

// With `condense`, this many rows of each code are shown until the reader asks for the rest.
const SHOWN_PER_CODE = 2;

interface Item {
  row: EvidenceRow;
  /** Set on the last row shown for a code that has more. */
  more: { code: string; count: number; last: string } | null;
}

/** Rows arrive in date order, so the ones kept are each code's earliest. */
function condensed(rows: EvidenceRow[], expanded: Set<string>): Item[] {
  const byCode = new Map<string, EvidenceRow[]>();
  for (const row of rows) {
    byCode.set(row.code, [...(byCode.get(row.code) ?? []), row]);
  }
  return rows.flatMap((row) => {
    const same = byCode.get(row.code)!;
    const position = same.indexOf(row);
    if (expanded.has(row.code) || same.length <= SHOWN_PER_CODE + 1) {
      return [{ row, more: null }];
    }
    if (position >= SHOWN_PER_CODE) {
      return [];
    }
    const more =
      position === SHOWN_PER_CODE - 1
        ? { code: row.code, count: same.length - SHOWN_PER_CODE, last: same[same.length - 1].date }
        : null;
    return [{ row, more }];
  });
}

interface Props {
  patientId: string;
  /** Identifies what `load` returns besides the patient, such as the definition's judgments. */
  requestKey: string;
  load: (signal: AbortSignal) => Promise<EvidenceRow[]>;
  /** Starts the record count line, as in "Counts because of 3 records". */
  lead: string;
  emptyMessage: string;
  onClose: () => void;
  /** Fold repeats of the same code, for records with hundreds of rows. */
  condense?: boolean;
  children?: ReactNode;
}

interface Loaded {
  key: string;
  rows: EvidenceRow[] | null;
  error: string | null;
}

export default function EvidencePanel({
  patientId,
  requestKey,
  load,
  lead,
  emptyMessage,
  onClose,
  condense = false,
  children,
}: Props) {
  const panel = useRef<HTMLElement>(null);
  const scrolledTo = useRef<string | null>(null);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const key = JSON.stringify([patientId, requestKey]);
  // The caller passes a new function each render, so only the key decides when to refetch.
  const loader = useRef(load);
  loader.current = load;

  useEffect(() => {
    const controller = new AbortController();
    setExpanded(new Set());
    loader.current(controller.signal)
      .then((rows) => setLoaded({ key, rows, error: null }))
      .catch((error: Error) => {
        if (error.name !== "AbortError") {
          setLoaded({ key, rows: null, error: error.message });
        }
      });
    return () => controller.abort();
  }, [key]);

  // Results for an earlier patient or definition must not appear under the current one.
  const current = loaded?.key === key ? loaded : null;
  const items = useMemo(() => {
    const rows = current?.rows ?? [];
    return condense ? condensed(rows, expanded) : rows.map((row) => ({ row, more: null }));
  }, [current, condense, expanded]);

  // Scroll once the rows are in, since the page may be too short before that. Changing the
  // definition keeps the same patient, so it shouldn't move the page.
  useEffect(() => {
    if (current && scrolledTo.current !== patientId) {
      scrolledTo.current = patientId;
      panel.current?.scrollIntoView({ block: "start", behavior: "smooth" });
    }
  }, [current, patientId]);

  return (
    <section
      ref={panel}
      aria-label="Evidence"
      className="scroll-mt-6 min-w-0 rounded-xl bg-card p-6 ring-1 ring-line lg:sticky lg:top-6"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="font-serif text-2xl font-semibold">
            Patient <span className="font-mono text-xl">{patientId.slice(0, 6)}</span>
          </h2>
          {current?.rows && current.rows.length > 0 && (
            <p className="mt-1 text-sm text-ink-soft">
              {lead} {current.rows.length}{" "}
              {current.rows.length === 1 ? "record" : "records"}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={onClose}
          className="shrink-0 rounded-md px-3 py-1 text-sm font-medium text-ink-soft ring-1 ring-line hover:ring-ink-faint"
        >
          Close
        </button>
      </div>

      {children}

      {!current && <p className="mt-5 text-sm text-ink-soft">Loading the records.</p>}
      {current?.error && (
        <p role="alert" className="mt-5 text-sm">
          Couldn't load the records: {current.error}.
        </p>
      )}
      {current?.rows?.length === 0 && (
        <p className="mt-5 rounded-lg bg-paper p-4 text-sm">
          {emptyMessage}
        </p>
      )}
      {current?.rows && current.rows.length > 0 && (
        <ol className="mt-6 space-y-5 border-l-2 border-line pl-5">
          {items.map(({ row, more }) => (
            <li key={`${row.table}-${row.row}`} className="relative text-sm">
              <span
                aria-hidden="true"
                className={`absolute top-1 -left-[1.72rem] size-3 rounded-full ring-4 ring-card ${
                  row.table === "observations" ? "bg-amber" : "bg-accent"
                }`}
              />
              <p className="text-xs font-medium text-ink-faint tabular-nums">{row.date}</p>
              <div className="mt-0.5 flex items-baseline justify-between gap-4">
                <span className="font-medium">{plainName(row)}</span>
                {row.value && (
                  <span className="shrink-0 font-serif text-lg font-semibold tabular-nums">
                    {row.value}
                    {row.units === "%" ? "%" : ` ${row.units}`}
                  </span>
                )}
              </div>
              <p className="mt-0.5 font-mono text-xs text-ink-faint">
                {row.table}.csv line {row.row}
              </p>
              {more && (
                <button
                  type="button"
                  onClick={() => setExpanded(new Set([...expanded, more.code]))}
                  className="mt-1.5 text-xs font-medium text-accent underline underline-offset-2"
                >
                  Show {more.count} more like this, up to {more.last}
                </button>
              )}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
