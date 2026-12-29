import { useEffect, useMemo, useState } from "react";

import { fetchEmerge, fetchEmergeEvidence, type EmergeResult, type EmergeStatus } from "./api";
import EvidencePanel from "./EvidencePanel";
import PatientList from "./PatientList";

const STATUSES: { id: EmergeStatus; label: string; dot: string }[] = [
  { id: "case", label: "Case", dot: "bg-accent" },
  { id: "control", label: "Control", dot: "bg-amber" },
  { id: "neither", label: "Neither", dot: "bg-line" },
];

const HEADINGS: Record<EmergeStatus, { title: string; note: string }> = {
  case: {
    title: "Cases match exactly one of five paths",
    note: "Select a path to list only its patients. A type 1 code would rule out all five, but this data has none.",
  },
  control: {
    title: "Controls meet all six requirements",
    note: "Family history isn't recorded in this data, so the last one is assumed, as the published version does.",
  },
  neither: {
    title: "No case path fits, and at least one control requirement isn't met",
    note: "Select a requirement to list the patients who don't meet it. A patient can miss several.",
  },
};

interface RuleRow {
  id: string;
  name: string;
  text: string;
  /** Null when there's nothing to filter by. */
  count: number | null;
}

function ruleRows(data: EmergeResult, status: EmergeStatus): RuleRow[] {
  if (status === "case") {
    return data.paths.map((path) => ({
      id: path.id,
      name: `Path ${path.id.replace("path_", "")}`,
      text: path.text,
      count: path.count,
    }));
  }
  return data.criteria.map((rule) => ({
    id: rule.id,
    name: rule.id,
    text: rule.text,
    count: status === "neither" ? rule.failed : null,
  }));
}

export default function PublishedAlgorithm() {
  const [data, setData] = useState<EmergeResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<EmergeStatus>("case");
  const [rule, setRule] = useState<string | null>(null);
  const [selectedPatient, setSelectedPatient] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchEmerge(controller.signal)
      .then(setData)
      .catch((err: Error) => {
        if (err.name !== "AbortError") {
          setError(err.message);
        }
      });
    return () => controller.abort();
  }, []);

  const patients = useMemo(
    () =>
      data?.patients.filter(
        (patient) =>
          patient.status === status &&
          (rule === null || patient.path === rule || patient.failed_controls.includes(rule)),
      ) ?? [],
    [data, status, rule],
  );

  if (error) {
    return (
      <p role="alert" className="mt-8 text-sm">
        Couldn't load the published algorithm: {error}.
      </p>
    );
  }
  if (!data) {
    return <p className="mt-8 text-sm text-ink-soft">Running the published algorithm.</p>;
  }

  const rows = ruleRows(data, status);
  const heading = HEADINGS[status];
  const selected = patients.find((patient) => patient.id === selectedPatient);
  const path = data.paths.find((item) => item.id === selected?.path);
  const missed = data.criteria.filter((item) => selected?.failed_controls.includes(item.id));

  return (
    <div className="mt-8">
      <h2 className="font-serif text-2xl font-semibold">Published algorithm</h2>
      <p className="mt-1 max-w-3xl text-sm leading-6 text-ink-soft">
        The 2011 eMERGE type 2 diabetes algorithm, run on the same patients. It wants two kinds of
        evidence for a case and a clean record for a control. The rules are as published, but the
        codes are my translation. "Neither" doesn't mean a patient has no diabetes, only that the
        record supports neither label.
      </p>

      <div className="mt-5 grid gap-3 sm:grid-cols-3">
        {STATUSES.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={item.id === status}
            onClick={() => {
              setStatus(item.id);
              setRule(null);
              setSelectedPatient(null);
            }}
            className="rounded-xl bg-card p-4 text-left ring-1 ring-line transition-shadow hover:ring-ink-faint aria-pressed:ring-2 aria-pressed:ring-accent"
          >
            <span className="flex items-center gap-2 text-sm font-medium">
              <span aria-hidden="true" className={`size-2.5 rounded-full ${item.dot}`} />
              {item.label}
            </span>
            <span className="mt-1 block font-serif text-4xl font-semibold tabular-nums">
              {data.counts[item.id].toLocaleString()}
            </span>
            <span className="text-xs text-ink-faint tabular-nums">
              {((100 * data.counts[item.id]) / data.population).toFixed(1)}% of{" "}
              {data.population.toLocaleString()}
            </span>
          </button>
        ))}
      </div>

      <section aria-label="Rules" className="mt-5 rounded-lg bg-card px-4 py-3 text-sm ring-1 ring-line">
        <p className="font-medium">{heading.title}</p>
        <ul className="mt-2 space-y-0.5">
          {rows.map((row) => {
            const content = (
              <>
                <span className="flex gap-3">
                  <span className="w-12 shrink-0 font-medium">{row.name}</span>
                  <span className="text-ink-soft">{row.text}</span>
                </span>
                {row.count !== null && (
                  <span className="shrink-0 tabular-nums">
                    {row.count.toLocaleString()} {row.count === 1 ? "patient" : "patients"}
                  </span>
                )}
              </>
            );
            return (
              <li key={row.id}>
                {row.count ? (
                  <button
                    type="button"
                    aria-pressed={rule === row.id}
                    onClick={() => {
                      setRule(rule === row.id ? null : row.id);
                      setSelectedPatient(null);
                    }}
                    className="-mx-2 flex w-[calc(100%+1rem)] justify-between gap-4 rounded-md px-2 py-1 text-left hover:bg-paper aria-pressed:bg-accent-wash aria-pressed:ring-1 aria-pressed:ring-accent-soft"
                  >
                    {content}
                  </button>
                ) : (
                  <div className="flex justify-between gap-4 py-1">{content}</div>
                )}
              </li>
            );
          })}
        </ul>
        <p className="mt-2 text-xs text-ink-faint">{heading.note}</p>
      </section>

      <div className="mt-5 grid gap-6 lg:grid-cols-[21rem_minmax(0,1fr)] lg:items-start">
        <PatientList
          patients={patients}
          selectedId={selectedPatient}
          loading={false}
          onSelect={setSelectedPatient}
        />
        {selected ? (
          <EvidencePanel
            patientId={selected.id}
            requestKey="emerge"
            load={(signal) => fetchEmergeEvidence(selected.id, signal)}
            lead="Decided by"
            emptyMessage="There's no record to show, because the result comes from what's missing."
            onClose={() => setSelectedPatient(null)}
            condense
          >
            <div className="mt-4 rounded-lg bg-paper px-4 py-3 text-sm">
              {path && (
                <>
                  <p className="font-medium">Case, path {path.id.replace("path_", "")}</p>
                  <p className="mt-1 text-ink-soft">{path.text}</p>
                </>
              )}
              {status === "control" && (
                <>
                  <p className="font-medium">Control</p>
                  <p className="mt-1 text-ink-soft">
                    Meets all six requirements. Shown here are two visits and every glucose and
                    HbA1c result.
                  </p>
                </>
              )}
              {status === "neither" && (
                <>
                  <p className="font-medium">
                    {selected.has_type_2_code
                      ? "Has a type 2 code, but fits no case path"
                      : "Not a case"}
                    . Fails these control requirements:
                  </p>
                  <ul className="mt-1 list-disc pl-5 text-ink-soft">
                    {missed.map((item) => (
                      <li key={item.id}>{item.text}</li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          </EvidencePanel>
        ) : (
          <div className="hidden rounded-xl border border-dashed border-line p-12 text-center lg:block">
            <p className="font-serif text-xl">Why is this patient here?</p>
            <p className="mt-2 text-sm text-ink-soft">
              Select a patient to see the rule and the records that decided it.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
