"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ReactFlow, Background, Controls, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

const API = process.env.NEXT_PUBLIC_GRAPHGUARD_API_URL ?? "http://127.0.0.1:8000";
const DEFAULT_ISSUE = "Add currency support to checkout across request, response, pricing, and order storage.";

type Workspace = { id: string; name: string; active_snapshot_id: string | null; repositories: { slug: string; service: string }[] };
type Job = { id: string; state: string; snapshot_id: string | null; report: Record<string, unknown>; error: string | null };
type Freshness = { snapshot_current: boolean; repositories: { repository: string; indexed_revision: string; status: string; dirty_worktree?: boolean }[] };
type Hit = { repository: string; path: string; score: number; reasons: string[]; evidence_ids: string[] };
type Retrieval = { retrieval_run_id: string; snapshot_id: string; files: Hit[]; cache_status: string; latency_ms: number };
type Bundle = { bundle_id: string; snapshot_id: string; mode: string; accounting: { estimated_input_tokens: number; estimated_evidence_tokens: number; serialized_bytes: number; selected_groups: string[]; omitted_groups: string[]; available_input_tokens: number; counting_method: string }; aliases: Record<string, string>; rendered_input: string };
type Fact = { kind: string; claim_id: string; evidence_refs?: string[]; [key: string]: unknown };
type Change = { kind: string; claim_id: string; repository: string; path: string; action: string; rationale: string; supporting_fact_ids: string[]; order: number };
type Plan = { schema_version: string; workspace_snapshot_id: string; evidence_bundle_id: string; issue: string; summary: string; facts: Fact[]; changes: Change[]; verification: { claim_id: string; command_id: string; rationale: string }[]; risks: { claim_id: string; assessment: string }[]; unknowns: { claim_id: string; description: string }[] };
type Finding = { code: string; claim_id: string; detail: string };
type Validation = { valid: boolean; findings: Finding[]; claims: { claim_id: string; status: string }[]; snapshot_current: boolean; semantic_review_required: boolean };
type Planned = { plan_id: string; planning_run_id: string; planning_status: string; error: string | null; plan: Plan; provider: string; usage: { input_tokens: number | null; output_tokens: number | null; total_tokens: number | null; model_calls: number }; validation: Validation };
type Graph = { nodes: { id: string; kind: string; name: string; evidence_id: string | null }[]; edges: { id: string; source: string; target: string; kind: string; evidence_ids: string[] }[] };
type Evidence = { id: string; repository?: string; path?: string; revision?: string; start_line?: number; end_line?: number; lines?: { number: number; text: string }[]; origin_kind?: string; key?: string; value?: string };

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`${response.status}: ${detail.slice(0, 600)}`);
  }
  return response.json() as Promise<T>;
}

function download(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

function graphLayout(graph: Graph): { nodes: Node[]; edges: Edge[] } {
  const columns = new Map<string, number>();
  const nodes = graph.nodes.map((node, index) => {
    const kind = node.kind;
    const row = columns.get(kind) ?? 0;
    columns.set(kind, row + 1);
    const x = kind.includes("route") ? 310 : kind.includes("database") ? 620 : 0;
    return { id: node.id, position: { x, y: (row % 12) * 72 + Math.floor(index / 24) * 900 },
      data: { label: `${kind}: ${node.name}` }, style: { width: 250, border: "1px solid #538ec7", borderRadius: 8, fontSize: 11, background: "#10243a", color: "#f0f7ff" } };
  });
  const edges = graph.edges.map((edge) => ({ id: edge.id, source: edge.source, target: edge.target,
    label: edge.kind, style: { stroke: "#48c6bc" }, labelStyle: { fill: "#bfd9e7", fontSize: 10 } }));
  return { nodes, edges };
}

export default function Home() {
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [freshness, setFreshness] = useState<Freshness | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [issue, setIssue] = useState(DEFAULT_ISSUE);
  const [retrieval, setRetrieval] = useState<Retrieval | null>(null);
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [comparison, setComparison] = useState<{ reference: Bundle; compact: Bundle } | null>(null);
  const [mode, setMode] = useState<"reference" | "compact">("compact");
  const [ceiling, setCeiling] = useState(6000);
  const [provider, setProvider] = useState<"fixture" | "ollama">("fixture");
  const [model, setModel] = useState("");
  const [planned, setPlanned] = useState<Planned | null>(null);
  const [validation, setValidation] = useState<Validation | null>(null);
  const [graph, setGraph] = useState<Graph | null>(null);
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [showInput, setShowInput] = useState(false);

  const refresh = useCallback(async () => {
    const workspaces = await request<Workspace[]>("/workspaces");
    const current = workspaces[0] ?? null;
    setWorkspace(current);
    if (current?.active_snapshot_id) {
      const [fresh, currentGraph] = await Promise.all([
        request<Freshness>(`/workspaces/${current.id}/freshness`),
        request<Graph>(`/workspaces/${current.id}/graph?limit=200`),
      ]);
      setFreshness(fresh);
      setGraph(currentGraph);
    }
  }, []);

  useEffect(() => { refresh().catch((cause) => setError(String(cause))); }, [refresh]);
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.state)) return;
    const timer = window.setInterval(async () => {
      try {
        const next = await request<Job>(`/jobs/${job.id}`);
        setJob(next);
        if (next.state === "succeeded") await refresh();
      } catch (cause) { setError(String(cause)); }
    }, 1200);
    return () => window.clearInterval(timer);
  }, [job, refresh]);

  async function run(label: string, action: () => Promise<void>) {
    setBusy(label); setError("");
    try { await action(); } catch (cause) { setError(String(cause)); } finally { setBusy(""); }
  }

  async function index() {
    if (!workspace) return;
    await run("Indexing", async () => {
      const started = await request<{ job_id: string; state: string }>(`/workspaces/${workspace.id}/index`, { revisions: {} });
      setJob({ id: started.job_id, state: started.state, snapshot_id: null, report: {}, error: null });
    });
  }

  async function retrieve() {
    if (!workspace) return;
    await run("Retrieving", async () => {
      const found = await request<Retrieval>(`/workspaces/${workspace.id}/retrieve`, { issue });
      setRetrieval(found); setBundle(null); setComparison(null); setPlanned(null); setValidation(null);
    });
  }

  async function preview() {
    if (!workspace || !retrieval) return;
    await run("Packaging context", async () => {
      const result = await request<Bundle>(`/workspaces/${workspace.id}/context-preview`, {
        retrieval_run_id: retrieval.retrieval_run_id, issue, mode, input_ceiling: ceiling,
      });
      setBundle(result); setPlanned(null); setValidation(null);
    });
  }

  async function compareContexts() {
    if (!workspace || !retrieval) return;
    await run("Comparing input sizes", async () => {
      const make = (selectedMode: "reference" | "compact") => request<Bundle>(
        `/workspaces/${workspace.id}/context-preview`,
        { retrieval_run_id: retrieval.retrieval_run_id, issue, mode: selectedMode, input_ceiling: ceiling },
      );
      const [reference, compact] = await Promise.all([make("reference"), make("compact")]);
      setComparison({ reference, compact });
      setBundle(mode === "reference" ? reference : compact);
      setPlanned(null); setValidation(null);
    });
  }

  async function plan() {
    if (!workspace || !bundle) return;
    await run("Planning", async () => {
      const result = await request<Planned>(`/workspaces/${workspace.id}/plans`, {
        bundle_id: bundle.bundle_id, provider, model: provider === "ollama" ? model : null,
      });
      if (result.plan.evidence_bundle_id !== bundle.bundle_id) {
        const expanded = await request<Omit<Bundle, "bundle_id"> & { id: string }>(
          `/bundles/${result.plan.evidence_bundle_id}`,
        );
        setBundle({ ...expanded, bundle_id: expanded.id });
      }
      setPlanned(result); setValidation(result.validation);
    });
  }

  async function inspect(id: string) {
    await run("Loading source", async () => setEvidence(await request<Evidence>(`/evidence/${id}`)));
  }

  async function injectInvalidClaim() {
    if (!planned) return;
    const modified: Plan = structuredClone(planned.plan);
    modified.facts.push({ kind: "file", claim_id: "DEMO_INVALID_FILE", repository: workspace?.repositories[0]?.slug ?? "unknown", path: "src/file-that-does-not-exist.ts", evidence_refs: Object.keys(bundle?.aliases ?? {}).filter((key) => key.startsWith("E")).slice(0, 1) });
    await run("Validating", async () => {
      setValidation(await request<Validation>(`/plans/${planned.plan_id}/validate`, { plan: modified }));
    });
  }

  const flow = useMemo(() => graph ? graphLayout(graph) : { nodes: [], edges: [] }, [graph]);
  const disabled = Boolean(busy);

  return <main className="shell">
    <header className="topbar"><div><span className="mark">GG</span><strong>GraphGuard</strong><span className="subtitle">Evidence grounded change intelligence</span></div><span className="provider">LOCAL WORKSPACE</span></header>
    <div className="layout">
      <aside className="sidebar panel">
        <h2>Repositories</h2>
        <p className="muted">{workspace?.name ?? "Loading workspace…"}</p>
        {workspace?.repositories.map((repo) => {
          const state = freshness?.repositories.find((item) => item.repository === repo.slug);
          return <div className="repo" key={repo.slug}><strong>{repo.slug}</strong><small>{repo.service}</small><span className={`status ${state?.status === "current" ? "good" : "warn"}`}>{state?.status ?? "not indexed"}</span><code>{state?.indexed_revision?.slice(0, 10) ?? "—"}</code></div>;
        })}
        <button onClick={index} disabled={disabled || !workspace}>Index registered repos</button>
        {job && <p role="status" className="muted">Job: {job.state}{job.error ? ` — ${job.error}` : ""}</p>}
        {freshness && !freshness.snapshot_current && <p className="notice">Snapshot is outdated or the working tree is dirty.</p>}
        <p className="muted small">Committed source only. Existing fixture repositories are preserved.</p>
      </aside>

      <div className="content">
        {error && <div className="error" role="alert">{error}</div>}
        {busy && <div className="loading" role="status">{busy}…</div>}
        <section className="panel issue-panel"><div className="section-heading"><h1>Change request</h1><span>01 / INVESTIGATE</span></div><label htmlFor="issue">Issue description</label><textarea id="issue" value={issue} onChange={(event) => setIssue(event.target.value)} rows={3} maxLength={20000} /><div className="actions"><button onClick={retrieve} disabled={disabled || !workspace?.active_snapshot_id || !issue.trim()}>Retrieve evidence</button><span className="muted">{retrieval ? `${retrieval.cache_status} · ${retrieval.latency_ms} ms` : "No retrieval yet"}</span></div></section>

        <div className="columns">
          <section className="panel"><div className="section-heading"><h2>Impacted files</h2><span>{retrieval?.files.length ?? 0} RANKED</span></div>{!retrieval && <p className="empty">Retrieve an issue to see source-backed candidates.</p>}{retrieval?.files.map((hit, index) => <div className="hit" key={`${hit.repository}:${hit.path}`}><div><span className="rank">{String(index + 1).padStart(2, "0")}</span><strong>{hit.repository}</strong><code>{hit.path}</code></div><p>{hit.reasons.join(" · ") || "lexical match"}</p><button className="text-button" onClick={() => hit.evidence_ids[0] && inspect(hit.evidence_ids[0])}>Open evidence ↗</button></div>)}</section>
          <section className="panel graph-panel"><div className="section-heading"><h2>Source graph</h2><span>{graph?.nodes.length ?? 0} NODES · {graph?.edges.length ?? 0} EDGES</span></div>{graph ? <div className="flow"><ReactFlow nodes={flow.nodes} edges={flow.edges} fitView onNodeClick={(_, node) => { const id = graph.nodes.find((item) => item.id === node.id)?.evidence_id; if (id) inspect(id); }}><Background color="#30506d" /><Controls /></ReactFlow></div> : <p className="empty">Index repositories to inspect their relationships.</p>}</section>
        </div>

        <section className="panel"><div className="section-heading"><h2>Context inspector</h2><span>02 / PACKAGE</span></div><div className="actions"><label>Mode <select value={mode} onChange={(event) => setMode(event.target.value as "reference" | "compact")}><option value="compact">Compact</option><option value="reference">Reference</option></select></label><label>Estimated input ceiling <input type="number" min={50} max={6000} value={ceiling} onChange={(event) => setCeiling(Number(event.target.value))} /></label><button onClick={preview} disabled={disabled || !retrieval}>Build context</button><button className="secondary" onClick={compareContexts} disabled={disabled || !retrieval}>Compare both, no model</button></div>{comparison && <p className="muted">Reference: {comparison.reference.accounting.estimated_input_tokens} estimated tokens / {comparison.reference.accounting.selected_groups.length} groups. Compact: {comparison.compact.accounting.estimated_input_tokens} / {comparison.compact.accounting.selected_groups.length} groups. Coverage may differ.</p>}{bundle && <><div className="metrics"><div><strong>{bundle.accounting.estimated_input_tokens}</strong><span>estimated input tokens</span></div><div><strong>{bundle.accounting.serialized_bytes}</strong><span>serialized bytes</span></div><div><strong>{bundle.accounting.selected_groups.length}</strong><span>selected groups</span></div><div><strong>{bundle.accounting.omitted_groups.length}</strong><span>omitted groups</span></div></div><p className="muted small">{bundle.accounting.counting_method}. Available: {bundle.accounting.available_input_tokens} estimated tokens. Model use is measured separately.</p><details><summary>Selected and omitted evidence</summary><div className="alias-grid">{Object.entries(bundle.aliases).map(([alias, id]) => <div key={alias}><code>{alias}</code> → <code>{id.slice(0, 16)}…</code>{alias.startsWith("E") && <button className="text-button" onClick={() => inspect(id)}>Source</button>}</div>)}</div><p>Omitted: {bundle.accounting.omitted_groups.join(", ") || "none"}</p></details><details><summary>Exact rendered model input</summary><pre className="raw">{showInput ? bundle.rendered_input : "Input hidden until opened."}</pre><button className="text-button" onClick={() => setShowInput(!showInput)}>{showInput ? "Hide input" : "Show input"}</button></details></>}</section>

        <section className="panel"><div className="section-heading"><h2>Change plan</h2><span>03 / PLAN & VALIDATE</span></div><div className="actions"><label>Provider <select value={provider} onChange={(event) => setProvider(event.target.value as "fixture" | "ollama")}><option value="fixture">Fixture demo (0 model calls)</option><option value="ollama">Local Ollama</option></select></label>{provider === "ollama" && <label>Installed model <input value={model} onChange={(event) => setModel(event.target.value)} placeholder="model name" /></label>}<button onClick={plan} disabled={disabled || !bundle || (provider === "ollama" && !model.trim())}>Generate plan</button></div>{!planned && <p className="empty">Create a context bundle, then choose a provider.</p>}{planned && <><p className="muted">{planned.provider} · {planned.usage.model_calls} model calls · input {planned.usage.input_tokens ?? "unreported"} / output {planned.usage.output_tokens ?? "unreported"} tokens · run {planned.planning_status}</p>{planned.error && <p className="notice" role="status">Planning follow-up: {planned.error}</p>}<p>{planned.plan.summary}</p><h3>Facts</h3>{planned.plan.facts.map((fact) => <div className="claim" key={fact.claim_id}><code>{fact.claim_id}</code> {fact.kind} <span>{String(fact.repository ?? fact.relation ?? fact.node_id ?? "")}</span> <code>{String(fact.path ?? "")}</code><div>{fact.evidence_refs?.map((alias) => <button className="text-button" key={alias} onClick={() => bundle?.aliases[alias] && inspect(bundle.aliases[alias])}>{alias} ↗</button>)}</div></div>)}<h3>Proposed edits</h3>{planned.plan.changes.map((change) => <div className="claim" key={change.claim_id}><code>{change.claim_id}</code> <strong>{change.repository}/{change.path}</strong><p>{change.action}</p><small>{change.rationale}</small></div>)}<h3>Verification</h3>{planned.plan.verification.length ? planned.plan.verification.map((item) => <p key={item.claim_id}>{item.command_id}: {item.rationale}</p>) : <p className="muted">No approved commands proposed.</p>}<h3>Risks and unknowns</h3>{planned.plan.risks.map((item) => <p key={item.claim_id}>{item.assessment}</p>)}{planned.plan.unknowns.map((item) => <p key={item.claim_id}>{item.description}</p>)}<div className="actions"><button onClick={injectInvalidClaim} disabled={disabled}>Inject invalid file claim and revalidate</button><button className="secondary" onClick={() => download("graphguard-plan.json", JSON.stringify(planned, null, 2), "application/json")}>Export JSON</button><button className="secondary" onClick={() => download("graphguard-plan.md", `# ${planned.plan.issue}\n\n${planned.plan.summary}\n\n## Changes\n${planned.plan.changes.map((item) => `- ${item.repository}/${item.path}: ${item.action}`).join("\n")}\n`, "text/markdown")}>Export Markdown</button></div></>}</section>

        {validation && <section className="panel"><div className="section-heading"><h2>Validation</h2><span className={validation.valid ? "good" : "bad"}>{validation.valid ? "SUPPORTED REFERENCES" : "UNSUPPORTED CLAIMS"}</span></div><p className="muted">Independent checks; semantic review is still required. Snapshot {validation.snapshot_current ? "current" : "stale"}.</p>{validation.findings.length ? validation.findings.map((finding, index) => <div className="finding" key={`${finding.claim_id}-${index}`}><code>{finding.claim_id}</code><strong>{finding.code}</strong><span>{finding.detail}</span></div>) : <p>No deterministic validation findings.</p>}</section>}
      </div>
    </div>
    {evidence && <div className="drawer-backdrop" onClick={() => setEvidence(null)}><aside className="drawer" role="dialog" aria-modal="true" aria-label="Source evidence" onClick={(event) => event.stopPropagation()}><div className="section-heading"><h2>Source evidence</h2><button className="secondary" onClick={() => setEvidence(null)}>Close</button></div><p><strong>{evidence.repository ?? "Trusted configuration"}</strong> / {evidence.path ?? evidence.key}</p><p className="muted small">{evidence.revision?.slice(0, 12)} · evidence {evidence.id}</p>{evidence.lines ? <pre className="source">{evidence.lines.map((line) => `${String(line.number).padStart(4, " ")}  ${line.text}`).join("\n")}</pre> : <pre className="source">{evidence.value}</pre>}</aside></div>}
  </main>;
}
