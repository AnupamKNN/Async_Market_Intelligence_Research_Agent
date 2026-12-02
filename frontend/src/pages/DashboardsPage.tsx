import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, BarChart3, CalendarClock, LayoutDashboard, LoaderCircle, Pencil, Sparkles, Trash2, X } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import DashboardResultPanel from "../components/charts/DashboardResultPanel";
import { dashboardsApi, type SavedDashboard, type SavedDashboardSummary } from "../services/dashboards";
import "./DashboardsPage.css";

function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function DashboardList({ onOpen }: { onOpen: (id: string) => void }) {
  const [items, setItems] = useState<SavedDashboardSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    setLoading(true);
    dashboardsApi.list()
      .then(setItems)
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Unable to load saved dashboards."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(load, [load]);

  return (
    <main className="dashboards-page">
      <header className="dashboards-header">
        <Link to="/workspace" className="dashboards-back"><ArrowLeft size={17} /> Workspace</Link>
        <div className="dashboards-brand"><LayoutDashboard size={18} /> MarketLens AI</div>
      </header>
      <section className="dashboards-content">
        <div className="dashboards-intro">
          <span className="dashboards-eyebrow">YOUR WORKSPACE</span>
          <h1>Saved dashboards</h1>
          <p>Interactive dashboards generated from your prompts, datasets and visual references.</p>
        </div>
        {loading && <div className="dashboard-state"><LoaderCircle className="spin" size={20} /> Loading dashboards...</div>}
        {error && <div className="dashboard-error" role="alert">{error}</div>}
        {!loading && !error && items.length === 0 && (
          <div className="dashboards-empty">
            <LayoutDashboard size={30} />
            <h2>No saved dashboards yet</h2>
            <p>Ask the dashboard builder to create an interactive view from your dataset.</p>
            <Link to="/workspace" className="dashboard-primary-link">Generate a dashboard</Link>
          </div>
        )}
        <div className="dashboards-list">
          {items.map((item) => (
            <article className="dashboard-list-card" key={item.id}>
              <span className="dashboard-list-icon"><BarChart3 size={20} /></span>
              <button
                type="button"
                className="dashboard-list-open"
                onClick={() => onOpen(item.id)}
                aria-label={`Open ${item.title}`}
              >
                <span className="dashboard-list-copy">
                  <strong>{item.title}</strong>
                    <small><CalendarClock size={13} /> Updated {formatDate(item.updated_at)} · {item.chart_count} charts</small>
                </span>
                <span className="dashboard-list-arrow">Open dashboard →</span>
              </button>
              <div className="dashboard-list-actions">
                <button
                  type="button"
                  aria-label={`Rename ${item.title}`}
                  title="Rename dashboard"
                  onClick={async () => {
                    const nextTitle = window.prompt("Rename dashboard", item.title);
                    if (nextTitle === null) return;
                    if (!nextTitle.trim()) {
                      setError("Dashboard name cannot be empty.");
                      return;
                    }
                    try {
                      const updated = await dashboardsApi.rename(item.id, nextTitle.trim());
                      setItems((current) => current.map((entry) => entry.id === item.id
                        ? { ...entry, title: updated.title, updated_at: updated.updated_at }
                        : entry));
                      setError("");
                    } catch (reason) {
                      setError(reason instanceof Error ? reason.message : "Unable to rename dashboard.");
                    }
                  }}
                >
                  <Pencil size={15} />
                </button>
                <button
                  type="button"
                  className="dashboard-list-delete"
                  aria-label={`Delete ${item.title}`}
                  title="Delete dashboard"
                  onClick={async () => {
                    if (!window.confirm(`Delete \"${item.title}\"? This cannot be undone.`)) return;
                    try {
                      await dashboardsApi.delete(item.id);
                      setItems((current) => current.filter((entry) => entry.id !== item.id));
                      setError("");
                    } catch (reason) {
                      setError(reason instanceof Error ? reason.message : "Unable to delete dashboard.");
                    }
                  }}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}

function DashboardDetail({ dashboardId, onBack }: { dashboardId: string; onBack: () => void }) {
  const navigate = useNavigate();
  const [dashboard, setDashboard] = useState<SavedDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");
  const [savingTitle, setSavingTitle] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let active = true;
    dashboardsApi.get(dashboardId)
      .then((value) => {
        if (!active) return;
        setDashboard(value);
        setTitleDraft(value.title);
      })
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Unable to load this dashboard."))
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [dashboardId]);

  const snapshot = dashboard?.snapshot;

  const saveTitle = async () => {
    if (!dashboard || !titleDraft.trim()) return;
    setSavingTitle(true);
    try {
      const updated = await dashboardsApi.rename(dashboard.id, titleDraft.trim());
      setDashboard(updated);
      setEditingTitle(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to rename dashboard.");
    } finally {
      setSavingTitle(false);
    }
  };

  const deleteDashboard = async () => {
    if (!dashboard || !window.confirm("Delete this saved dashboard?")) return;
    setDeleting(true);
    try {
      await dashboardsApi.delete(dashboard.id);
      navigate("/dashboards", { replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to delete dashboard.");
    } finally {
      setDeleting(false);
    }
  };

  if (loading) return <main className="dashboards-page"><div className="dashboard-state"><LoaderCircle className="spin" size={20} /> Loading dashboard...</div></main>;
  if (error && !dashboard) return <main className="dashboards-page"><div className="dashboard-error">{error}</div><button type="button" onClick={onBack}>Back to dashboards</button></main>;
  if (!dashboard || !snapshot) return null;

  return (
    <main className="dashboards-page dashboard-detail-page">
      <header className="dashboards-header">
        <button type="button" className="dashboards-back" onClick={onBack}><ArrowLeft size={17} /> Dashboards</button>
        <div className="dashboards-brand"><LayoutDashboard size={18} /> MarketLens AI</div>
        <div className="dashboard-header-actions">
          <button
            type="button"
            className="dashboard-refine-button"
            onClick={() => navigate(`/workspace?prompt=${encodeURIComponent(`Refine this dashboard and its analysis: ${snapshot.question}`)}`)}
          >
            <Sparkles size={15} /> Refine in workspace
          </button>
          <button type="button" className="dashboard-delete-button" onClick={() => void deleteDashboard()} disabled={deleting} title="Delete dashboard"><Trash2 size={16} /></button>
        </div>
      </header>
      <section className="dashboard-detail-content" style={{
        background: snapshot.design_spec?.palette.background ?? undefined,
        color: snapshot.design_spec?.palette.text ?? undefined,
      }}>
        <div className="dashboard-detail-heading">
          <div>
            <span className="dashboards-eyebrow">GENERATED DASHBOARD</span>
            {editingTitle ? (
              <form className="dashboard-title-form" onSubmit={(event) => { event.preventDefault(); void saveTitle(); }}>
                <input value={titleDraft} maxLength={100} onChange={(event) => setTitleDraft(event.target.value)} aria-label="Dashboard title" />
                <button type="submit" disabled={savingTitle}>Save</button>
                <button type="button" onClick={() => { setTitleDraft(dashboard.title); setEditingTitle(false); }}><X size={15} /></button>
              </form>
            ) : (
              <h1>{dashboard.title}<button type="button" className="dashboard-edit-title" onClick={() => setEditingTitle(true)} aria-label="Rename dashboard"><Pencil size={15} /></button></h1>
            )}
          </div>
          <span className="dashboard-updated"><CalendarClock size={14} /> Updated {formatDate(dashboard.updated_at)}</span>
        </div>

        {error && <div className="dashboard-error" role="alert">{error}</div>}

        <DashboardResultPanel
          snapshot={{ ...snapshot, title: dashboard.title }}
          hideHeading
        />

        {snapshot.report && (
          <details className="dashboard-source-report">
            <summary>View supporting research report</summary>
            <div className="dashboard-markdown"><ReactMarkdown remarkPlugins={[remarkGfm]}>{snapshot.report}</ReactMarkdown></div>
          </details>
        )}

      </section>
    </main>
  );
}

export default function DashboardsPage() {
  const navigate = useNavigate();
  const { dashboardId } = useParams();
  if (dashboardId) return <DashboardDetail dashboardId={dashboardId} onBack={() => navigate("/dashboards")} />;
  return <DashboardList onOpen={(id) => navigate(`/dashboards/${encodeURIComponent(id)}`)} />;
}
