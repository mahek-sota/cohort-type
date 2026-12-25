import { useEffect, useMemo, useState } from "react";

import { fetchTierEvidence, fetchTiers, type CaseTiers as TierData, type Tier } from "./api";
import EvidencePanel from "./EvidencePanel";
import PatientList from "./PatientList";

const TIER_STYLE: Record<Tier, string> = {
  confirmed: "bg-accent",
  probable: "bg-amber",
  not_a_case: "bg-line",
};

export default function CaseTiers() {
  const [data, setData] = useState<TierData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tier, setTier] = useState<Tier>("confirmed");
  const [selectedPatient, setSelectedPatient] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchTiers(controller.signal)
      .then(setData)
      .catch((err: Error) => {
        if (err.name !== "AbortError") {
          setError(err.message);
        }
      });
    return () => controller.abort();
  }, []);

  const patients = useMemo(
    () => data?.patients.filter((patient) => patient.tier === tier) ?? [],
    [data, tier],
  );

  if (error) {
    return (
      <p role="alert" className="mt-8 text-sm">
        Couldn't load the case tiers: {error}.
      </p>
    );
  }
  if (!data) {
    return <p className="mt-8 text-sm text-ink-soft">Loading the case tiers.</p>;
  }

  const spec = data.rules.tiers.find((item) => item.tier === tier)!;
  const summary = data.tiers.find((item) => item.tier === tier)!;
  const ruleText = Object.fromEntries(
    data.rules.tiers.flatMap((item) => item.rules.map((rule) => [rule.id, rule.text])),
  );
  const selected = patients.find((patient) => patient.id === selectedPatient);
  const threshold = data.rules.hba1c_threshold;

  return (
    <div className="mt-8">
      <h2 className="font-serif text-2xl font-semibold">Case tiers</h2>
      <p className="mt-1 max-w-3xl text-sm leading-6 text-ink-soft">
        A fixed classification of every patient, separate from the definition you build. A
        qualifying HbA1c is {threshold}% or higher, and a diabetes code is a diagnosis or
        complication. Prediabetes doesn't count.
      </p>

      <div className="mt-5 grid gap-3 sm:grid-cols-3">
        {data.tiers.map((item) => (
          <button
            key={item.tier}
            type="button"
            aria-pressed={item.tier === tier}
            onClick={() => {
              setTier(item.tier);
              setSelectedPatient(null);
            }}
            className="rounded-xl bg-card p-4 text-left ring-1 ring-line transition-shadow hover:ring-ink-faint aria-pressed:ring-2 aria-pressed:ring-accent"
          >
            <span className="flex items-center gap-2 text-sm font-medium">
              <span aria-hidden="true" className={`size-2.5 rounded-full ${TIER_STYLE[item.tier]}`} />
              {item.label}
            </span>
            <span className="mt-1 block font-serif text-4xl font-semibold tabular-nums">
              {item.count.toLocaleString()}
            </span>
            <span className="text-xs text-ink-faint tabular-nums">
              {((100 * item.count) / data.population).toFixed(1)}% of{" "}
              {data.population.toLocaleString()}
            </span>
          </button>
        ))}
      </div>

      <div className="mt-5 rounded-lg bg-card px-4 py-3 text-sm ring-1 ring-line">
        <p className="font-medium">{spec.label} if any of these is true</p>
        <ul className="mt-1 space-y-1">
          {spec.rules.map((rule) => (
            <li key={rule.id} className="flex justify-between gap-4">
              <span className="text-ink-soft">{rule.text}</span>
              <span className="shrink-0 tabular-nums">
                {summary.rule_counts[rule.id].toLocaleString()} patients
              </span>
            </li>
          ))}
        </ul>
        {spec.rules.length > 1 && (
          <p className="mt-1 text-xs text-ink-faint">A patient can match more than one rule.</p>
        )}
      </div>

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
            requestKey="tiers"
            load={(signal) => fetchTierEvidence(selected.id, signal)}
            lead="Placed here by"
            emptyMessage={`No diabetes code and no HbA1c at or above ${threshold}% in the record.`}
            onClose={() => setSelectedPatient(null)}
          >
            <div className="mt-4 rounded-lg bg-paper px-4 py-3 text-sm">
              <p className="font-medium">{spec.label}</p>
              <ul className="mt-1 list-disc pl-5 text-ink-soft">
                {selected.rules.map((id) => (
                  <li key={id}>{ruleText[id]}</li>
                ))}
              </ul>
            </div>
          </EvidencePanel>
        ) : (
          <div className="hidden rounded-xl border border-dashed border-line p-12 text-center lg:block">
            <p className="font-serif text-xl">Why is this patient here?</p>
            <p className="mt-2 text-sm text-ink-soft">
              Select a patient to see the rule and the records that placed them.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
