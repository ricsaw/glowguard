import React, { useState } from "react";
import { recommend } from "./api.js";
import { ConflictBanner, ProductCard } from "./components.jsx";

const SKIN = ["", "oily", "dry", "combination", "normal", "sensitive"];
const CONCERNS = [
  ["acne", "Acne / breakouts"], ["aging", "Fine lines"], ["dark_spots", "Dark spots"],
  ["redness", "Redness"], ["dryness", "Dryness"], ["dullness", "Dullness"], ["large_pores", "Pores"],
];

export default function App() {
  const [freeText, setFreeText] = useState("");
  const [skin, setSkin] = useState("");
  const [concerns, setConcerns] = useState([]);
  const [routine, setRoutine] = useState("");
  const [state, setState] = useState({ loading: false, error: null, data: null });
  const toggle = (c) => setConcerns((cs) => (cs.includes(c) ? cs.filter((x) => x !== c) : [...cs, c]));

  async function submit(e) {
    e.preventDefault();
    setState({ loading: true, error: null, data: null });
    try {
      const data = await recommend({
        free_text: freeText,
        skin_type: skin || null,
        concerns,
        routine: routine.split(",").map((s) => s.trim()).filter(Boolean),
      });
      setState({ loading: false, error: null, data });
    } catch (err) {
      setState({ loading: false, error: err.message, data: null });
    }
  }

  const { data } = state;
  return (
    <main>
      <header className="top">
        <p className="eyebrow">YOUR SKINCARE, SIMPLIFIED</p><h1>GlowGuard<span className="brand-dot">.</span></h1>
        <p>Find skincare that fits your skin and routine. Check for ingredient conflicts along the way.</p>
      </header>

      <form onSubmit={submit} className="form">
        <label>Describe your skin in your own words
          <textarea rows={2} value={freeText} onChange={(e) => setFreeText(e.target.value)}
            placeholder="e.g. Oily in summer, dry in winter. I get breakouts on my chin." />
        </label>
        <div className="row">
          <label>Skin type
            <select value={skin} onChange={(e) => setSkin(e.target.value)}>
              {SKIN.map((s) => <option key={s} value={s}>{s || "Not sure / use my description"}</option>)}
            </select>
          </label>
        </div>
        <fieldset>
          <legend>Concerns</legend>
          {CONCERNS.map(([k, l]) => (
            <label key={k} className="chk"><input type="checkbox" checked={concerns.includes(k)} onChange={() => toggle(k)} /> {l}</label>
          ))}
        </fieldset>
        <label>Active ingredients you already use (comma separated)
          <input value={routine} onChange={(e) => setRoutine(e.target.value)} placeholder="retinol, vitamin C serum, glycolic acid toner" />
        </label>
        <button disabled={state.loading}>{state.loading ? "Matching…" : "Find products"}</button>
      </form>

      {state.loading && <p role="status" className="muted loading">Checking your preferences and routine…</p>}
      {state.error && <p className="error" role="alert">{state.error}</p>}

      {data && (
        <>
          <details className="profile">
            <summary>Your matching preferences</summary>
            <p>
              Skin: <b>{data.profile.skin_types.join(", ") || "not specified"}</b> · Concerns: <b>{data.profile.concerns.map((c) => c.replace("_", " ")).join(", ") || "none"}</b> ·
              Routine actives: <b>{data.profile.routine.map((r) => r.category ? `${r.name} (${r.category.replace("_", " ")})` : r.name).join(", ") || "none"}</b>
            </p>
          </details>
          <ConflictBanner title="Your routine" report={data.routine_conflicts} />
          <div className="results-heading"><h2>Recommended for you</h2><span className="muted">{data.recommendations.length} picks</span></div>
          {data.recommendations.length === 0 && <p>No products matched. Try fewer concerns or a different skin type.</p>}
          <div className="grid">{data.recommendations.map((r) => <ProductCard key={r.product.id} rec={r} />)}</div>
          {data.excluded.length > 0 && (
            <details className="excluded-group">
              <summary>Excluded because of conflicts ({data.excluded.length})</summary>
              <div className="grid">{data.excluded.map((r) => <ProductCard key={r.product.id} rec={r} excluded />)}</div>
            </details>
          )}
          <p className="disclaimer">{data.disclaimer}</p>
        </>
      )}
    </main>
  );
}
