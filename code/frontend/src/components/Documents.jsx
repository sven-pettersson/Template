import { useEffect, useRef, useState } from "react";
import { deleteJson, getJson, postForm, postJson } from "../api.js";

// Upload documents (PDF, .txt, .md). Each is stored as a document with sections
// (one per PDF page), split into chunks with embeddings, and can be searched
// semantically. Same pattern as Items.jsx.
export default function Documents() {
  const [documents, setDocuments] = useState([]);
  const [open, setOpen] = useState(null); // full document with sections
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState(null);
  const [searching, setSearching] = useState(false);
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
      const created = await postForm("/api/documents", form);
      fileInput.current.value = "";
      setNotice(
        created.embedding_error
          ? `Stored, but not embedded: ${created.embedding_error}`
          : `Stored with ${created.chunk_count} chunks.`,
      );
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function search(event) {
    event.preventDefault();
    setError("");
    setSearching(true);
    try {
      setHits(await postJson("/api/documents/search", { query, limit: 5 }));
    } catch (e) {
      setError(e.message);
    } finally {
      setSearching(false);
    }
  }

  async function reindex(doc) {
    setError("");
    setNotice("");
    try {
      const result = await postJson(`/api/documents/${doc.id}/index`, {});
      setNotice(
        result.embedding_error
          ? `"${doc.title}": ${result.chunk_count} chunks, not embedded: ${result.embedding_error}`
          : `"${doc.title}": ${result.embedded_count} chunks embedded with ${result.embedding_model}.`,
      );
      await load();
    } catch (e) {
      setError(e.message);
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
      <form onSubmit={search} style={{ display: "flex", gap: "0.5rem", marginBottom: "1rem" }}>
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search the documents..."
          required
          style={{ flex: 1 }}
        />
        <button type="submit" disabled={searching}>
          {searching ? "Searching..." : "Search"}
        </button>
      </form>
      {error && <p style={{ color: "#b00020" }}>{error}</p>}
      {notice && <p>{notice}</p>}
      {hits && (
        <div style={{ marginBottom: "1rem" }}>
          <h3>Results</h3>
          {hits.length === 0 ? (
            <p>No matches (are the documents embedded?).</p>
          ) : (
            <ol>
              {hits.map((hit) => (
                <li key={hit.chunk_id} style={{ marginBottom: "0.5rem" }}>
                  <strong>{hit.document_title}</strong>
                  {hit.section_label && <> – {hit.section_label}</>} (score {hit.score.toFixed(3)})
                  <div style={{ whiteSpace: "pre-wrap", background: "#f5f5f5", padding: "0.5rem" }}>
                    {hit.text.length > 400 ? `${hit.text.slice(0, 400)}...` : hit.text}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
      {documents.length === 0 ? (
        <p>No documents yet.</p>
      ) : (
        <ul>
          {documents.map((doc) => (
            <li key={doc.id} style={{ marginBottom: "0.5rem" }}>
              <strong>{doc.title}</strong> ({doc.source_type}, {doc.section_count} sections,{" "}
              {doc.embedded_count}/{doc.chunk_count} chunks embedded,{" "}
              {new Date(doc.created_at).toLocaleString()}){" "}
              <button type="button" onClick={() => toggle(doc)}>
                {open?.id === doc.id ? "Hide" : "Show"}
              </button>{" "}
              <button type="button" onClick={() => reindex(doc)}>
                Index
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
