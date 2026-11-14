import React from "react";

export const SEVERITY = {
  avoid: { label: "Flagged: avoid", cls: "avoid" },
  caution: { label: "Flagged: caution", cls: "caution" },
  none_found: { label: "No conflicts found in our rule set", cls: "none" },
};

export function ConflictBanner({ title, report }) {
  if (!report) return null;
  const s = SEVERITY[report.status];
  return (
    <section className={`banner ${s.cls}`} aria-live="polite">
      <h3>{title}: {s.label}</h3>
      {report.flags.length === 0 && (
        <p>None found in our rule set. That is not a guarantee that a routine is safe.</p>
      )}
      <ul>
        {report.flags.map((f, i) => (
          <li key={i}>
            <strong className={f.severity}>{f.severity}</strong>{" "}
            {f.pair.map((p) => p.replace("_", " ")).join(" + ")}: {f.reason}
            {!f.verified && <em className="unverified"> (rule not yet source-verified)</em>}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function ProductCard({ rec, excluded = false }) {
  const p = rec.product;
  const s = SEVERITY[rec.conflicts.status];
  return (
    <article className={`card ${excluded ? "excluded" : ""}`}>
      <header>
        <div>
          <h4>{p.name}</h4>
          <p className="muted">{p.brand} · {p.category}{p.price != null && ` · $${p.price.toFixed(2)}`}</p>
        </div>
        <span className={`pill ${s.cls}`}>{s.label}</span>
      </header>
      {excluded ? (
        <p className="muted">Excluded from your picks because it would conflict with your routine.</p>
      ) : (
        <>
          <p>{rec.explanation}</p>
          {rec.routine_note && <p className="note">{rec.routine_note}</p>}
        </>
      )}
      {rec.conflicts.flags.length > 0 && (
        <ul className="flags">
          {rec.conflicts.flags.map((f, i) => (
            <li key={i}><strong className={f.severity}>{f.severity}</strong> {f.reason}</li>
          ))}
        </ul>
      )}
      <details>
        <summary>Ingredients ({p.ingredients_raw.length})</summary>
        <p className="inci">{p.ingredients_raw.join(", ")}</p>
        {p.categories.length > 0 && <p className="muted">Active categories found: {p.categories.map((c) => c.replace("_", " ")).join(", ")}</p>}
      </details>
      {!excluded && (
        <footer className="muted">
          match score {rec.score.toFixed(2)} · explanation: {rec.explanation_source}
          {rec.grounded ? " · ingredient claims verified against product record" : ""}
          {p.synthetic ? " · demo product" : ""}
        </footer>
      )}
    </article>
  );
}
