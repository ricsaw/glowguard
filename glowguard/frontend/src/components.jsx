import React, { useState } from "react";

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

const REASONS = {
  error: "Claude was unavailable, so the template was used",
  ungrounded: "Claude's text named an ingredient or number not in this product's record, so it was discarded",
  claim_guard: "Claude's text made a claim we don't allow, so it was discarded",
  invalid_output: "Claude's reply was unusable, so the template was used",
};

function ProductImage({ product }) {
  const [failedUrl, setFailedUrl] = useState(null);
  const url = product.image_url;
  const valid = typeof url === "string" && (/^https:\/\//i.test(url) || /^\/(?!\/)/.test(url));
  if (!valid || failedUrl === url) return null;   // no photo tile when there is no image (HF enrichment is off by default)
  return <div className="product-image">
    <img src={url} alt={product.name} loading="lazy" referrerPolicy="no-referrer" onError={() => setFailedUrl(url)} />
  </div>;
}

export function ProductCard({ rec, excluded = false }) {
  const p = rec.product;
  const s = SEVERITY[rec.conflicts.status] || { label: "Check unavailable", cls: "caution" };
  const ingredients = p.ingredients_raw || [];
  return (
    <article className={`card ${excluded ? "excluded" : ""}`}>
      <div className="product-top">
        <ProductImage product={p} />
        <header>
          <p className="eyebrow">{p.brand}</p>
          <h4>{p.name}</h4>
          <p className="muted">{p.category}</p>
        </header>
      </div>
      <span className={`pill ${s.cls}`}>{s.label}</span>
      {excluded && <p className="muted">Excluded because of a routine conflict.</p>}
      {rec.routine_note && <p className="note">{rec.routine_note}</p>}
      {rec.conflicts.flags.length > 0 && <ul className="flags">
        {rec.conflicts.flags.map((f, i) => <li key={i}><strong className={f.severity}>{f.severity}</strong> {f.reason}{!f.verified && <em className="unverified"> (rule not yet source-verified)</em>}</li>)}
      </ul>}
      {!excluded && <details className="product-details">
        <summary>Why this was suggested</summary>
        <p>{rec.explanation}</p>
      </details>}
      <details className="product-details">
        <summary>Ingredients <span className="count">{ingredients.length}</span></summary>
        <p className="inci">{ingredients.join(", ")}</p>
        {p.categories?.length > 0 && <p className="muted">Active categories: {p.categories.map(c => c.replaceAll("_", " ")).join(", ")}</p>}
      </details>
      {!excluded && <details className="product-details technical">
        <summary>Match details</summary>
        <p className="muted">Match score: {Number(rec.score).toFixed(2)} ·{" "}
          {rec.explanation_source === "llm"
            ? "Explanation written by Claude; ingredient claims checked against the product record"
            : `Explanation from template${REASONS[rec.fallback_reason] ? ` (${REASONS[rec.fallback_reason]})` : ""}${rec.grounded ? "; ingredient claims checked against the product record" : ""}`}</p>
      </details>}
    </article>
  );
}
