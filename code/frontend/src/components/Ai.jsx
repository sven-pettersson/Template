import { useEffect, useState } from "react";
import { getJson, postJson } from "../api.js";

// Send a prompt to an AI target. Target, model and GPU can be chosen per call;
// empty fields use the settings (AI_DEFAULT_TARGET, AI_<TARGET>_MODEL, AI_<TARGET>_GPU).
export default function Ai() {
  const [targets, setTargets] = useState([]);
  const [target, setTarget] = useState("");
  const [model, setModel] = useState("");
  const [gpu, setGpu] = useState("");
  const [system, setSystem] = useState("");
  const [prompt, setPrompt] = useState("");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    getJson("/api/ai/targets").then(setTargets).catch((e) => setError(e.message));
  }, []);

  const selected = targets.find((t) => t.name === target) || targets.find((t) => t.default);

  async function send(event) {
    event.preventDefault();
    setError("");
    setResult(null);
    setBusy(true);
    try {
      const body = { prompt };
      if (system) body.system = system;
      if (target) body.target = target;
      if (model) body.model = model;
      if (gpu) body.gpu = gpu;
      setResult(await postJson("/api/ai/chat", body));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>AI</h2>
      <form onSubmit={send} style={{ display: "grid", gap: "0.5rem" }}>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <label>
            Target{" "}
            <select value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="">(default)</option>
              {targets.map((t) => (
                <option key={t.name} value={t.name} disabled={!t.configured}>
                  {t.name} – {t.provider} {t.configured ? "" : "(not configured)"}
                </option>
              ))}
            </select>
          </label>
          <input placeholder={`Model (default: ${selected?.model ?? "?"})`} value={model} onChange={(e) => setModel(e.target.value)} />
          {selected?.runs_locally && (
            <label>
              GPU{" "}
              <select value={gpu} onChange={(e) => setGpu(e.target.value)}>
                <option value="">(setting: {selected.gpu})</option>
                <option value="auto">auto</option>
                <option value="on">on</option>
                <option value="off">off (CPU)</option>
              </select>
            </label>
          )}
        </div>
        <input placeholder="System prompt (optional)" value={system} onChange={(e) => setSystem(e.target.value)} />
        <textarea placeholder="Prompt" rows={5} value={prompt} onChange={(e) => setPrompt(e.target.value)} required />
        <button type="submit" disabled={busy} style={{ justifySelf: "start" }}>
          {busy ? "Waiting for answer..." : "Send"}
        </button>
      </form>
      {targets.some((t) => !t.configured) && (
        <p style={{ color: "#666" }}>
          Not configured: {targets.filter((t) => !t.configured).map((t) => `${t.name} (${t.missing.join(", ")})`).join("; ")}
        </p>
      )}
      {error && <p style={{ color: "#b00020" }}>{error}</p>}
      {result && (
        <div>
          <p style={{ color: "#666" }}>
            {result.target} · {result.provider} · {result.model} · {result.input_tokens ?? "?"} in / {result.output_tokens ?? "?"} out
            {result.stop_reason && ` · ${result.stop_reason}`}
          </p>
          <pre style={{ whiteSpace: "pre-wrap", background: "#f5f5f5", padding: "0.75rem" }}>{result.text || "(empty answer)"}</pre>
        </div>
      )}
    </section>
  );
}
