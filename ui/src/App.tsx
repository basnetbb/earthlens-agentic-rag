import { FormEvent, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type {
  BBox,
  ChatResponse,
  HealthResponse,
  MonitoringSummary,
  NdviResponse,
  SceneCandidate,
} from "./types";

type View = "ask" | "explore" | "monitor";
type IconName =
  | "activity"
  | "arrow"
  | "book"
  | "check"
  | "cloud"
  | "compass"
  | "external"
  | "globe"
  | "leaf"
  | "message"
  | "satellite"
  | "search"
  | "spark"
  | "thumbDown"
  | "thumbUp";

type ChatMessage = {
  id: string;
  role: "assistant" | "user";
  text: string;
  response?: ChatResponse;
  pending?: boolean;
  error?: boolean;
};

const SUGGESTED_QUESTIONS = [
  "What scale factor and offset apply to surface reflectance?",
  "Which QA_PIXEL bits identify cloud shadow and snow?",
  "What is the difference between Level-1 and Level-2 products?",
];

const AOI_PRESETS: Record<string, { label: string; bbox: BBox }> = {
  yakima: { label: "Yakima agriculture", bbox: [-120.6, 46.55, -120.55, 46.59] },
  seattle: { label: "Seattle urban", bbox: [-122.36, 47.58, -122.31, 47.62] },
  rainier: { label: "Mount Rainier", bbox: [-121.92, 46.82, -121.88, 46.86] },
};

function Icon({ name, size = 20 }: { name: IconName; size?: number }) {
  const paths: Record<IconName, React.ReactNode> = {
    activity: <><path d="M3 12h4l2-7 4 14 2-7h6"/><path d="M4 3h16a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z"/></>,
    arrow: <><path d="M5 12h14"/><path d="m13 6 6 6-6 6"/></>,
    book: <><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2Z"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    cloud: <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>,
    compass: <><circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/></>,
    external: <><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></>,
    globe: <><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/></>,
    leaf: <><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 18 2 18 2c1 5.5-.5 12-7 13"/><path d="M2 21c0-3 1.85-5.36 5.08-6.94C9.22 13 12 12 16 12"/></>,
    message: <><path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4Z"/><path d="M8 9h8M8 13h5"/></>,
    satellite: <><path d="m13 7 4 4-6 6-4-4 6-6Z"/><path d="m4 16-2 2 4 4 2-2M16 4l2-2 4 4-2 2M14 10l-4 4M6 2a9 9 0 0 0 16 16M2 6a13 13 0 0 0 16 16"/></>,
    search: <><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,
    spark: <><path d="m12 3-1.6 4.4L6 9l4.4 1.6L12 15l1.6-4.4L18 9l-4.4-1.6L12 3Z"/><path d="m5 14-.8 2.2L2 17l2.2.8L5 20l.8-2.2L8 17l-2.2-.8L5 14Z"/></>,
    thumbDown: <><path d="M17 14V2M9 18.5 10 14H4.2a2 2 0 0 1-1.9-2.6l2.3-7A2 2 0 0 1 6.5 3H17v11l-4.5 6.5a2 2 0 0 1-3.5-2Z"/><path d="M17 2h3a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-3"/></>,
    thumbUp: <><path d="M7 10v12M15 5.5 14 10h5.8a2 2 0 0 1 1.9 2.6l-2.3 7a2 2 0 0 1-1.9 1.4H7V10l4.5-6.5a2 2 0 0 1 3.5 2Z"/><path d="M7 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h3"/></>,
  };
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths[name]}
    </svg>
  );
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date(value));
}

function StatusPill({ health }: { health: HealthResponse | null }) {
  const healthy = health?.status === "healthy";
  return (
    <div className={`status-pill ${healthy ? "healthy" : "checking"}`}>
      <span className="status-dot" />
      {healthy ? "Systems operational" : health ? "Service degraded" : "Checking systems"}
    </div>
  );
}

function Sidebar({ view, onChange }: { view: View; onChange: (view: View) => void }) {
  return (
    <aside className="sidebar">
      <button className="brand" onClick={() => onChange("ask")} aria-label="EarthLens home">
        <span className="brand-mark"><Icon name="globe" size={23} /></span>
        <span><strong>EarthLens</strong><small>Geospatial intelligence</small></span>
      </button>

      <nav className="primary-nav" aria-label="Primary navigation">
        <button className={view === "ask" ? "active" : ""} onClick={() => onChange("ask")}>
          <Icon name="message" /><span>Ask EarthLens</span>
        </button>
        <button className={view === "explore" ? "active" : ""} onClick={() => onChange("explore")}>
          <Icon name="satellite" /><span>Explore imagery</span>
        </button>
        <button className={view === "monitor" ? "active" : ""} onClick={() => onChange("monitor")}>
          <Icon name="activity" /><span>Monitoring</span>
        </button>
      </nav>

      <div className="side-card">
        <span className="eyebrow">KNOWLEDGE BASE</span>
        <div className="source-row"><Icon name="book" /><span><strong>3 official sources</strong><small>USGS Landsat guidance</small></span></div>
        <div className="source-row"><Icon name="spark" /><span><strong>Hybrid retrieval</strong><small>BM25 · Dense · Reranked</small></span></div>
      </div>

      <div className="sidebar-footer">
        <span>Powered by</span>
        <strong>USGS · Planetary Computer</strong>
      </div>
    </aside>
  );
}

function FeedbackButtons({ responseId }: { responseId: string }) {
  const [selection, setSelection] = useState<-1 | 1 | null>(null);
  const [sending, setSending] = useState(false);

  async function rate(value: -1 | 1) {
    if (sending || selection) return;
    setSending(true);
    try {
      await api.feedback(responseId, value);
      setSelection(value);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="feedback-actions" aria-label="Rate this answer">
      <span>{selection ? "Thanks for your feedback" : "Was this useful?"}</span>
      <button className={selection === 1 ? "selected" : ""} onClick={() => rate(1)} disabled={sending || selection !== null} aria-label="Useful answer"><Icon name="thumbUp" size={16} /></button>
      <button className={selection === -1 ? "selected negative" : ""} onClick={() => rate(-1)} disabled={sending || selection !== null} aria-label="Not useful"><Icon name="thumbDown" size={16} /></button>
    </div>
  );
}

function ChatView() {
  const [question, setQuestion] = useState("");
  const [conversationId, setConversationId] = useState<string>();
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      text: "Ask me about Landsat Collection 2 products, surface reflectance, scale factors, or quality-assurance bands. I’ll answer from indexed USGS guidance and show exactly where the evidence came from.",
    },
  ]);
  const busy = messages.some((message) => message.pending);

  async function submit(event?: FormEvent, suggested?: string) {
    event?.preventDefault();
    const value = (suggested ?? question).trim();
    if (value.length < 3 || busy) return;
    setQuestion("");
    const userId = crypto.randomUUID();
    const pendingId = crypto.randomUUID();
    setMessages((current) => [
      ...current,
      { id: userId, role: "user", text: value },
      { id: pendingId, role: "assistant", text: "", pending: true },
    ]);
    try {
      const response = await api.chat(value, conversationId);
      setConversationId(response.conversation_id);
      setMessages((current) => current.map((message) => message.id === pendingId ? { id: pendingId, role: "assistant", text: response.answer, response } : message));
    } catch (error) {
      const text = error instanceof Error ? error.message : "EarthLens could not answer this question.";
      setMessages((current) => current.map((message) => message.id === pendingId ? { id: pendingId, role: "assistant", text, error: true } : message));
    }
  }

  return (
    <main className="workspace chat-workspace">
      <header className="page-header">
        <div><span className="eyebrow green">DOCUMENTATION RAG</span><h1>Ask EarthLens</h1><p>Evidence-first answers for Landsat workflows.</p></div>
        <div className="header-chip"><Icon name="spark" size={17} /> Claude · cited answers</div>
      </header>

      <section className="chat-panel">
        <div className="messages" aria-live="polite">
          {messages.map((message) => (
            <div key={message.id} className={`message-row ${message.role}`}>
              {message.role === "assistant" && <div className="avatar"><Icon name="globe" size={18} /></div>}
              <div className={`message ${message.error ? "error" : ""}`}>
                {message.pending ? (
                  <div className="thinking"><span /><span /><span /><em>Retrieving and checking evidence</em></div>
                ) : (
                  <>
                    <div className="message-text">{message.text}</div>
                    {message.response && (
                      <>
                        {message.response.citations.length > 0 && (
                          <div className="citations">
                            <span className="citation-label">Sources</span>
                            {message.response.citations.map((citation) => (
                              <a key={citation.chunk_id} href={citation.url} target="_blank" rel="noreferrer">
                                <span className="citation-number">{citation.number}</span>
                                <span><strong>{citation.title}</strong><small>{citation.section}</small></span>
                                <Icon name="external" size={15} />
                              </a>
                            ))}
                          </div>
                        )}
                        <div className="answer-meta">
                          <span className={`generation-badge ${message.response.generation_status}`}><Icon name="check" size={14} /> {message.response.generation_status}</span>
                          <span>{message.response.answer_model}</span>
                          <span>{message.response.prompt_tokens + message.response.completion_tokens} tokens</span>
                        </div>
                        <FeedbackButtons responseId={message.response.response_id} />
                      </>
                    )}
                  </>
                )}
              </div>
            </div>
          ))}
        </div>

        {messages.length === 1 && (
          <div className="suggestions">
            {SUGGESTED_QUESTIONS.map((item) => <button key={item} onClick={() => submit(undefined, item)}>{item}<Icon name="arrow" size={16} /></button>)}
          </div>
        )}

        <form className="composer" onSubmit={submit}>
          <textarea value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void submit(); } }} placeholder="Ask a question about Landsat documentation…" rows={2} maxLength={2000} />
          <button type="submit" disabled={question.trim().length < 3 || busy} aria-label="Send question"><Icon name="arrow" /></button>
          <span className="composer-hint">Enter to send · Shift + Enter for a new line</span>
        </form>
      </section>
    </main>
  );
}

function Metric({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return <div className="metric"><span>{label}</span><strong>{value}</strong>{detail && <small>{detail}</small>}</div>;
}

function ExploreView() {
  const [preset, setPreset] = useState("yakima");
  const [bbox, setBbox] = useState<BBox>(AOI_PRESETS.yakima.bbox);
  const [startDate, setStartDate] = useState("2024-07-01");
  const [endDate, setEndDate] = useState("2024-08-31");
  const [cloudCover, setCloudCover] = useState(10);
  const [scenes, setScenes] = useState<SceneCandidate[]>([]);
  const [selected, setSelected] = useState<SceneCandidate | null>(null);
  const [analysis, setAnalysis] = useState<NdviResponse | null>(null);
  const [searching, setSearching] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [excludeWater, setExcludeWater] = useState(false);
  const [excludeCirrus, setExcludeCirrus] = useState(false);
  const [error, setError] = useState<string>();

  function choosePreset(key: string) {
    setPreset(key);
    setBbox(AOI_PRESETS[key].bbox);
    setScenes([]);
    setSelected(null);
    setAnalysis(null);
  }

  async function search(event: FormEvent) {
    event.preventDefault();
    setSearching(true);
    setError(undefined);
    setAnalysis(null);
    try {
      const result = await api.searchScenes({ bbox, start_date: startDate, end_date: endDate, max_cloud_cover: cloudCover, limit: 5 });
      setScenes(result.scenes);
      setSelected(result.scenes[0] ?? null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Scene search failed.");
    } finally {
      setSearching(false);
    }
  }

  async function analyze() {
    if (!selected) return;
    setAnalyzing(true);
    setError(undefined);
    try {
      const result = await api.analyzeNdvi({ item_id: selected.item_id, bbox, mask: { exclude_water: excludeWater, exclude_cirrus: excludeCirrus } });
      setAnalysis(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "NDVI analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  }

  const areaLabel = useMemo(() => `${AOI_PRESETS[preset].label} · ${bbox.map((value) => value.toFixed(2)).join(", ")}`, [bbox, preset]);

  return (
    <main className="workspace explore-workspace">
      <header className="page-header">
        <div><span className="eyebrow green">LANDSAT 8/9 · COLLECTION 2</span><h1>Explore imagery</h1><p>Find a clear scene, then calculate quality-masked NDVI.</p></div>
        <div className="header-chip"><Icon name="satellite" size={17} /> Live STAC catalog</div>
      </header>

      <div className="explore-grid">
        <aside className="search-card">
          <div className="card-heading"><span className="step">01</span><div><h2>Define an area</h2><p>Choose a prepared small AOI.</p></div></div>
          <div className="preset-grid">
            {Object.entries(AOI_PRESETS).map(([key, item]) => <button key={key} className={preset === key ? "active" : ""} onClick={() => choosePreset(key)}><Icon name={key === "yakima" ? "leaf" : key === "seattle" ? "compass" : "cloud"} /><span>{item.label}</span></button>)}
          </div>
          <div className="coordinate-strip"><Icon name="compass" size={17} /><span>{areaLabel}</span></div>

          <form onSubmit={search}>
            <div className="field-row"><label>Start date<input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} required /></label><label>End date<input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} required /></label></div>
            <label className="range-label"><span>Maximum scene cloud cover <strong>{cloudCover}%</strong></span><input type="range" min="0" max="50" step="1" value={cloudCover} onChange={(event) => setCloudCover(Number(event.target.value))} /></label>
            <button className="primary-button" type="submit" disabled={searching}>{searching ? <><span className="spinner" /> Searching catalog</> : <><Icon name="search" size={18} /> Search Landsat scenes</>}</button>
          </form>

          <div className="divider" />
          <div className="card-heading compact"><span className="step">02</span><div><h2>Analysis options</h2><p>Applied after selecting a scene.</p></div></div>
          <label className="toggle-row"><span><strong>Exclude water</strong><small>Mask QA_PIXEL water bit</small></span><input type="checkbox" checked={excludeWater} onChange={(event) => setExcludeWater(event.target.checked)} /></label>
          <label className="toggle-row"><span><strong>Exclude cirrus</strong><small>Apply the optional cirrus mask</small></span><input type="checkbox" checked={excludeCirrus} onChange={(event) => setExcludeCirrus(event.target.checked)} /></label>
        </aside>

        <section className="results-column">
          {error && <div className="error-banner">{error}</div>}

          {scenes.length === 0 && !searching ? (
            <div className="empty-state"><div className="orbit"><Icon name="satellite" size={38} /></div><span className="eyebrow green">READY TO SEARCH</span><h2>Choose a place and time</h2><p>EarthLens searches the live Planetary Computer catalog and returns only Landsat scenes with every band needed for NDVI.</p></div>
          ) : (
            <>
              <div className="results-heading"><div><span className="eyebrow">SEARCH RESULTS</span><h2>{scenes.length} scene{scenes.length === 1 ? "" : "s"} found</h2></div><span>Sorted newest first</span></div>
              <div className="scene-list">
                {scenes.map((scene) => {
                  const complete = Object.values(scene.required_assets).every(Boolean);
                  return <button key={scene.item_id} className={`scene-card ${selected?.item_id === scene.item_id ? "selected" : ""}`} onClick={() => { setSelected(scene); setAnalysis(null); }}>
                    <div className="scene-icon"><Icon name="satellite" /></div>
                    <div className="scene-main"><strong>{formatDate(scene.acquired_at)}</strong><span>{scene.item_id}</span><small>{scene.platform.replace("-", " ")} · {scene.collection_id}</small></div>
                    <div className="scene-data"><strong>{scene.cloud_cover?.toFixed(1) ?? "—"}%</strong><span>scene cloud</span><small className={complete ? "complete" : "incomplete"}>{complete ? "All assets ready" : "Missing assets"}</small></div>
                  </button>;
                })}
              </div>

              {selected && !analysis && <div className="analyze-bar"><div><span>Selected scene</span><strong>{selected.item_id}</strong></div><button className="primary-button" onClick={analyze} disabled={analyzing || !Object.values(selected.required_assets).every(Boolean)}>{analyzing ? <><span className="spinner" /> Reading raster windows</> : <><Icon name="leaf" size={18} /> Calculate NDVI</>}</button></div>}
            </>
          )}

          {analysis && (
            <section className="analysis-card">
              <div className="analysis-heading"><div><span className="eyebrow green">ANALYSIS COMPLETE</span><h2>Vegetation signal</h2><p>{formatDate(analysis.acquired_at)} · {analysis.platform.replace("-", " ")}</p></div><span className="verified"><Icon name="check" size={15} /> Provenance recorded</span></div>
              <div className="analysis-content">
                <div className="ndvi-image-wrap"><img src={analysis.png_artifact} alt={`NDVI map for ${analysis.item_id}`} /><span>Masked Landsat surface reflectance</span></div>
                <div className="metric-grid">
                  <Metric label="Mean NDVI" value={analysis.statistics.mean.toFixed(3)} detail="AOI average" />
                  <Metric label="Median" value={analysis.statistics.median.toFixed(3)} detail="50th percentile" />
                  <Metric label="Valid pixels" value={analysis.valid_pixel_count.toLocaleString()} detail={`${(analysis.masked_pixel_fraction * 100).toFixed(1)}% masked`} />
                  <Metric label="Range" value={`${analysis.statistics.minimum.toFixed(2)} — ${analysis.statistics.maximum.toFixed(2)}`} detail="Minimum to maximum" />
                </div>
              </div>
              <div className="provenance-row"><div><span>Scene</span><strong>{analysis.item_id}</strong></div><div><span>Processing CRS</span><strong>{analysis.provenance.processing_crs}</strong></div><div><span>Raster shape</span><strong>{analysis.provenance.raster_shape.join(" × ")}</strong></div><div><span>Algorithm</span><strong>{analysis.provenance.algorithm_version}</strong></div></div>
              <button className="secondary-button" onClick={() => setAnalysis(null)}>Analyze another scene</button>
            </section>
          )}
        </section>
      </div>
    </main>
  );
}

function LineChart({
  values,
  labels,
  formatter,
}: {
  values: number[];
  labels: string[];
  formatter: (value: number) => string;
}) {
  const width = 420;
  const height = 130;
  const max = Math.max(...values, 1);
  const points = values.map((value, index) => {
    const x = values.length === 1 ? width / 2 : (index / (values.length - 1)) * width;
    const y = height - 10 - (value / max) * (height - 24);
    return { x, y, value };
  });
  return (
    <div className="line-chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img">
        <path className="chart-grid" d={`M0 ${height - 10}H${width} M0 ${height / 2}H${width}`} />
        {points.length > 1 && <polyline points={points.map((point) => `${point.x},${point.y}`).join(" ")} />}
        {points.map((point, index) => <circle key={labels[index]} cx={point.x} cy={point.y} r="3"><title>{`${labels[index]}: ${formatter(point.value)}`}</title></circle>)}
      </svg>
      <div className="chart-axis"><span>{labels[0]}</span><strong>{formatter(values.at(-1) ?? 0)} latest</strong><span>{labels.at(-1)}</span></div>
    </div>
  );
}

function BarChart({ values }: { values: Array<{ label: string; value: number }> }) {
  const max = Math.max(...values.map((item) => item.value), 1);
  if (values.length === 0) return <div className="no-data">No observations in this window</div>;
  return <div className="bar-chart">{values.map((item) => <div className="bar-row" key={item.label}><span title={item.label}>{item.label}</span><div><i style={{ width: `${(item.value / max) * 100}%` }} /></div><strong>{item.value}</strong></div>)}</div>;
}

function MonitoringView() {
  const [days, setDays] = useState(14);
  const [summary, setSummary] = useState<MonitoringSummary>();
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(undefined);
    api.monitoring(days)
      .then((result) => active && setSummary(result))
      .catch((caught) => active && setError(caught instanceof Error ? caught.message : "Monitoring data is unavailable."))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [days]);

  const labels = summary?.daily.map((item) => new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" }).format(new Date(`${item.day}T00:00:00`))) ?? [];
  return (
    <main className="workspace monitoring-workspace">
      <header className="page-header">
        <div><span className="eyebrow green">PRIVACY-SAFE OPERATIONS</span><h1>Monitoring</h1><p>Application quality, performance, usage, and user feedback.</p></div>
        <label className="window-control">Window<select value={days} onChange={(event) => setDays(Number(event.target.value))}><option value={7}>7 days</option><option value={14}>14 days</option><option value={30}>30 days</option><option value={90}>90 days</option></select></label>
      </header>
      {error && <div className="error-banner">{error}</div>}
      {loading && <div className="monitor-loading"><span className="spinner dark" /> Loading operational metrics</div>}
      {summary && !loading && <>
        <section className="summary-grid">
          <Metric label="Responses" value={summary.total_responses.toLocaleString()} detail={`${summary.window_days}-day total`} />
          <Metric label="Average latency" value={`${(summary.average_latency_ms / 1000).toFixed(2)}s`} detail="End-to-end chat" />
          <Metric label="Tokens" value={summary.total_tokens.toLocaleString()} detail="Prompt + completion" />
          <Metric label="Positive feedback" value={summary.positive_feedback_rate === null ? "—" : `${Math.round(summary.positive_feedback_rate * 100)}%`} detail={`${summary.feedback_count} ratings`} />
        </section>
        <section className="chart-grid-layout">
          <article className="chart-card"><div><span className="eyebrow">01 · USAGE</span><h2>Responses per day</h2></div><LineChart values={summary.daily.map((item) => item.responses)} labels={labels} formatter={(value) => Math.round(value).toString()} /></article>
          <article className="chart-card"><div><span className="eyebrow">02 · PERFORMANCE</span><h2>Average latency</h2></div><LineChart values={summary.daily.map((item) => item.average_latency_ms)} labels={labels} formatter={(value) => `${(value / 1000).toFixed(1)}s`} /></article>
          <article className="chart-card"><div><span className="eyebrow">03 · COST SIGNAL</span><h2>Tokens per day</h2></div><LineChart values={summary.daily.map((item) => item.tokens)} labels={labels} formatter={(value) => Math.round(value).toLocaleString()} /></article>
          <article className="chart-card"><div><span className="eyebrow">04 · QUALITY</span><h2>Answer outcomes</h2></div><BarChart values={summary.outcomes} /></article>
          <article className="chart-card"><div><span className="eyebrow">05 · RETRIEVAL</span><h2>Retrieval methods</h2></div><BarChart values={summary.retrieval_methods} /></article>
          <article className="chart-card"><div><span className="eyebrow">06 · USER SIGNAL</span><h2>Feedback ratings</h2></div><BarChart values={summary.feedback} /></article>
        </section>
        <p className="monitor-note">Updated {new Date(summary.generated_at).toLocaleString()}. Aggregates exclude questions, answers, credentials, and signed asset URLs.</p>
      </>}
    </main>
  );
}

export default function App() {
  const [view, setView] = useState<View>("ask");
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    let active = true;
    api.health().then((result) => active && setHealth(result)).catch(() => active && setHealth({ service: "EarthLens", version: "", environment: "", status: "degraded", checked_at: "", dependencies: {} }));
    return () => { active = false; };
  }, []);

  return (
    <div className="app-shell">
      <Sidebar view={view} onChange={setView} />
      <div className="app-main">
        <div className="topbar"><div className="mobile-brand"><span className="brand-mark"><Icon name="globe" size={20} /></span><strong>EarthLens</strong></div><StatusPill health={health} /><a href="/docs" target="_blank" rel="noreferrer">API docs <Icon name="external" size={14} /></a></div>
        {view === "ask" ? <ChatView /> : view === "explore" ? <ExploreView /> : <MonitoringView />}
      </div>
    </div>
  );
}
