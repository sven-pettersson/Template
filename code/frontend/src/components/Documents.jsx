import { useEffect, useRef, useState } from "react";
import { deleteJson, getJson, postForm } from "../api.js";

// Upload documents (PDF, .txt, .md). Each is stored as a document with sections
// (one per PDF page). Same pattern as Items.jsx.
export default function Documents() {
  const [documents, setDocuments] = useState([]);
  const [open, setOpen] = useState(null); // full document with sections
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileInput = useRef(null);

  const load = () => getJson("/api/documents").then(setDocuments).catch((e) => setError(e.message));

  useEffect(() => {
    load();
  }, []);

  async function upload(event) {
    event.preventDefault();
    const file = fileInput.current?.files?.[0];
    if (!file) return;
    setError("");
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      await postForm("/api/documents", form);
      fileInput.current.value = "";
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function toggle(doc) {
    if (open?.id === doc.id) return setOpen(null);
    try {
      setOpen(await getJson(`/api/documents/${doc.id}`));
    } catch (e) {
      setError(e.message);
    }
  }

  async function remove(doc) {
    if (!window.confirm(`Delete "${doc.title}"?`)) return;
    setError("");
    try {
      await deleteJson(`/api/documents/${doc.id}`);
      if (open?.id === doc.id) setOpen(null);
      await load();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <section>
      <h2>Documents</h2>
      <form onSubmit={upload} style={{ display: "flex", gap: "0.5rem", marginBottom: "1rem" }}>
        <input type="file" ref={fileInput} accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown" required />
        <button type="submit" disabled={busy}>
          {busy ? "Uploading..." : "Upload"}
        </button>
      </form>
      {error && <p style={{ color: "#b00020" }}>{error}</p>}
      {documents.length === 0 ? (
        <p>No documents yet.</p>
      ) : (
        <ul>
          {documents.map((doc) => (
            <li key={doc.id} style={{ marginBottom: "0.5rem" }}>
              <strong>{doc.title}</strong> ({doc.source_type}, {doc.section_count} sections,{" "}
              {new Date(doc.created_at).toLocaleString()}){" "}
              <button type="button" onClick={() => toggle(doc)}>
                {open?.id === doc.id ? "Hide" : "Show"}
              </button>{" "}
              <button type="button" onClick={() => remove(doc)}>
                Delete
              </button>
              {open?.id === doc.id && (
                <ol start={0} style={{ listStyle: "none", paddingLeft: "1rem" }}>
                  {open.sections.map((s) => (
                    <li key={s.id} style={{ marginTop: "0.5rem" }}>
                      <em>{s.label || s.kind}</em> ({s.char_count} chars)
                      <pre style={{ whiteSpace: "pre-wrap", margin: "0.25rem 0", background: "#f5f5f5", padding: "0.5rem" }}>
                        {s.text || "(no text)"}
                      </pre>
                    </li>
                  ))}
                </ol>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
