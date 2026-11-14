import React, { useEffect, useState } from "react";
import { recommend, health } from "./api.js";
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
  const [budget, setBudget] = useState("");
  const [routine, setRoutine] = useState("");
  const [state, setState] = useState({ loading: false, error: null, data: null });
  const [meta, setMeta] = useState(null);

  useEffect(() => { health().then(setMeta).catch(() => {}); }, []);

  const toggle = (c) => setConcerns((cs) => (cs.includes(c) ? cs.filter((x) => x !== c) : [...cs, c]));

  async function submit(e) {
    e.preventDefault();
    setState({ loading: true, error: null, data: null });
    try {
      const data = await recommend({
        free_text: freeText,
        skin_type: skin || null,
        concerns,
        budget: budget === "" ? null : Number(budget),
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
        <h1>GlowGuard</h1>
        <p>Describe your skin and routine. We match products to you and flag risky ingredient combinations <em>before</em> they cause irritation.</p>
        {meta && meta.source.startsWith("demo") && (
          <p className="demo">Running on a small synthetic demo catalog, not real products.</p>
        )}
      </header>

      <form onSubmit={submit} className="form">
        <label>Describe your skin in your own words
          <textarea rows={3} value={freeText} onChange={(e) => setFreeText(e.target.value)}
            placeholder="e.g. Oily in summer, dry in winter. I get breakouts on my chin. Under $30." />
        </label>
        <div className="row">
          <label>Skin type
            <select value={skin} onChange={(e) => setSkin(e.target.value)}>
              {SKIN.map((s) => <option key={s} value={s}>{s || "Not sure / use my description"}</option>)}
            </select>
          </label>
          <label>Max budget ($)
            <input type="number" min="0" value={budget} onChange={(e) => setBudget(e.target.value)}
              disabled={meta && meta.has_prices === false}
              placeholder={meta && meta.has_prices === false ? "No prices in this dataset" : ""} />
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

      {state.error && <p className="error" role="alert">{state.error}</p>}

      {data && (
        <>
          <section className="profile">
            <h2>What we understood</h2>
            <p>
              Skin: <b>{data.profile.skin_types.join(", ") || "not specified"}</b> · Concerns: <b>{data.profile.concerns.map((c) => c.replace("_", " ")).join(", ") || "none"}</b> ·
              {(!meta || meta.has_prices !== false) && <>Budget: <b>{data.profile.budget != null ? `$${data.profile.budget}` : "none"}</b> · </>}
              Routine actives: <b>{data.profile.routine.map((r) => r.category ? `${r.name} (${r.category.replace("_", " ")})` : r.name).join(", ") || "none"}</b>
            </p>
          </section>
          <ConflictBanner title="Your routine" report={data.routine_conflicts} />
          <h2>Recommended for you</h2>
          {data.recommendations.length === 0 && <p>No products matched. Try loosening the budget or skin type.</p>}
          <div className="grid">{data.recommendations.map((r) => <ProductCard key={r.product.id} rec={r} />)}</div>
          {data.excluded.length > 0 && (
            <>
              <h2>Excluded because of conflicts</h2>
              <div className="grid">{data.excluded.map((r) => <ProductCard key={r.product.id} rec={r} excluded />)}</div>
            </>
          )}
          <p className="disclaimer">{data.disclaimer}</p>
        </>
      )}
    </main>
  );
}
