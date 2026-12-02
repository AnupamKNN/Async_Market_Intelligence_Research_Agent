import { ResearchVisualizationsPanel } from "../components/charts/ResearchVisualizations";
import type { DashboardDesignSpec } from "../services/research";
import { createPortal } from "react-dom";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ChangeEvent,
  type ClipboardEvent as ReactClipboardEvent,
} from "react";

import {
  Activity,
  ArrowUp,
  Check,
  ChevronUp,
  CheckCircle2,
  CircleAlert,
  UserRound,
  Settings,
  Database,
  LoaderCircle,
  KeyRound,
  LogOut,
  LayoutDashboard,
  Menu,
  MessageSquare,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Plus,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  Workflow,
  X,
  Square,
  FileSpreadsheet,
  Paperclip,
} from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../context/useAuth";
import {
  researchApi,
  type ResearchConversationSummary,
  type ResearchEventPayload,
  type ResearchJobResponse,
  type ResearchVisualizations,
  type DatasetAnalyticsPlan,
  type UploadedDatasetAnalytics,
} from "../services/research";
import "./WorkspacePage.css";
import { UploadedDatasetAnalyticsPanel } from "../components/datasets/UploadedDatasetAnalyticsPanel";
import {
  datasetsApi,
  type DatasetUploadResponse,
} from "../services/datasets";
import {
  modelsApi,
  type ModelCatalogueResponse,
  type ModelProvider,
} from "../services/models";
import { referenceImagesApi } from "../services/referenceImages";
import { dashboardsApi, type DashboardSnapshot } from "../services/dashboards";
import DashboardResultPanel from "../components/charts/DashboardResultPanel";
import ResearchReportPanel from "../components/reports/ResearchReportPanel";

interface ProgressItem {
  stage: string;
  message: string;
}

interface ConversationMenuPosition {
  top: number;
  left: number;
}

interface UserMessage {
  id: string;
  role: "user";
  content: string;
  assistantMessageId: string;
}

interface ReferenceImageAttachment {
  id: string;
  file: File;
  previewUrl: string;
  serverImageId?: string;
}

interface ModelSelection {
  provider: ModelProvider;
  modelId: string;
}

type ResearchStatus =
  | "submitting"
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

interface AssistantMessage {
  id: string;
  role: "assistant";
  status: ResearchStatus;
  jobId?: string;
  datasetId?: string | null;
  progress: ProgressItem[];
  statusMessage?: string;
  report?: string;
  visualizations?: ResearchVisualizations | null;
  dashboardDesignSpec?: DashboardDesignSpec | null;
  taskMode?: "research" | "dashboard";
  dashboardSnapshot?: DashboardSnapshot | null;
  uploadedDatasetAnalyticsPlan?: DatasetAnalyticsPlan | null;
  uploadedDatasetAnalytics?: UploadedDatasetAnalytics | null;
  uploadedDatasetAnalyticsStatus?: string | null;
  error?: string;
  reportError?: string;
  connection: "connecting" | "connected" | "reconnecting" | "closed";
}

type ChatMessage = UserMessage | AssistantMessage;

const suggestions = [
  {
    icon: Database,
    category: "DATA ANALYTICS",
    title: "Explore sales performance",
    description: "Discover revenue trends and top-performing products.",
    prompt:
      "Analyze sales performance, identify the top revenue-driving products, and explain the monthly revenue trends.",
  },
  {
    icon: Search,
    category: "MARKET RESEARCH",
    title: "Understand customer markets",
    description: "Compare purchasing patterns across countries.",
    prompt:
      "Compare customer purchasing patterns across countries and identify the most valuable markets.",
  },
  {
    icon: Workflow,
    category: "BUSINESS INTELLIGENCE",
    title: "Investigate business trends",
    description: "Find patterns, anomalies and potential risks.",
    prompt:
      "Analyze the available retail data for important business trends, anomalies, and potential risks.",
  },
];

function createId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function parseEventPayload(data: string): ResearchEventPayload {
  try {
    const parsed: unknown = JSON.parse(data);

    if (parsed && typeof parsed === "object") {
      return parsed as ResearchEventPayload;
    }
  } catch {
    // Ignore malformed event payloads and use an empty payload.
  }

  return {};
}

function formatStage(stage: string): string {
  return stage
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

function resolveTaskMode(question: string): "research" | "dashboard" {
  const text = question.toLowerCase();
  return /\b(dashboard|visualization|visualisation)\b/.test(text)
    ? "dashboard"
    : "research";
}

function toChatMessages(jobs: ResearchJobResponse[]): ChatMessage[] {
  return jobs.flatMap((job): ChatMessage[] => {
    const report =
      typeof job.result?.report === "string" && job.result.report.trim()
        ? job.result.report
        : undefined;

    const isActive = job.status === "queued" || job.status === "running";
    // Completed historical jobs predate the dashboard task mode. Preserve
    // their original report presentation; infer mode only for active jobs.
    const taskMode = job.result?.task_mode ?? (isActive ? resolveTaskMode(job.question) : "research");

    const userMessage: UserMessage = {
      id: `${job.job_id}-user`,
      role: "user",
      content: job.question,
      assistantMessageId: job.job_id,
    };

    const assistantMessage: AssistantMessage = {
      id: job.job_id,
      role: "assistant",
      status: job.status,
      jobId: job.job_id,
      progress: [],
      statusMessage: isActive
        ? (taskMode === "dashboard" ? "Reconnecting to dashboard generation." : "Reconnecting to live research updates.")
        : undefined,
      report,
      visualizations: job.result?.visualizations ?? null,
      datasetId: job.result?.source_dataset_id ?? null,
      dashboardDesignSpec: job.result?.dashboard_design_spec ?? null,
      taskMode,
      dashboardSnapshot: job.result?.dashboard ?? null,
      uploadedDatasetAnalyticsPlan:
        job.result?.uploaded_dataset_analytics_plan ?? null,
      uploadedDatasetAnalytics:
        job.result?.uploaded_dataset_analytics ?? null,
      uploadedDatasetAnalyticsStatus:
        job.result?.uploaded_dataset_analytics_status ?? null,
      reportError:
        job.status === "completed" && !report && taskMode !== "dashboard"
          ? "The job completed, but no report was returned."
          : undefined,
      error: job.error || undefined,
      connection: isActive ? "connecting" : "closed",
    };

    return [userMessage, assistantMessage];
  });
}

function ConversationTitle({ title }: { title: string }) {
  const viewportRef = useRef<HTMLDivElement>(null);
  const textRef = useRef<HTMLSpanElement>(null);
  const [isOverflowing, setIsOverflowing] = useState(false);

  useEffect(() => {
    const viewport = viewportRef.current;
    const text = textRef.current;

    if (!viewport || !text) {
      return;
    }

    const measure = () => {
      setIsOverflowing(
        text.scrollWidth > viewport.clientWidth + 1,
      );
    };

    measure();

    const observer = new ResizeObserver(measure);

    observer.observe(viewport);
    observer.observe(text);

    return () => observer.disconnect();
  }, [title]);

  return (
    <div
      ref={viewportRef}
      className={`chat-history-title-viewport ${isOverflowing ? "is-overflowing" : ""
        }`}
      title={title}
    >
      <div className="chat-history-title-track">
        <span ref={textRef}>{title}</span>

        {isOverflowing && (
          <span aria-hidden="true">{title}</span>
        )}
      </div>
    </div>
  );
}

export default function WorkspacePage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  useEffect(() => {
    if (!accountMenuOpen) return;
    const closeOnOutsideClick = (event: PointerEvent) => {
      if (!(event.target instanceof Element)) return;
      if (!event.target.closest(".chat-account-wrap")) setAccountMenuOpen(false);
    };
    const closeOnEscape = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") setAccountMenuOpen(false);
    };
    document.addEventListener("pointerdown", closeOnOutsideClick);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutsideClick);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [accountMenuOpen]);

  const [prompt, setPrompt] = useState("");
  const [selectedDatasetFile, setSelectedDatasetFile] =
    useState<File | null>(null);

  const [uploadedDataset, setUploadedDataset] =
    useState<DatasetUploadResponse | null>(null);

  const [datasetUploading, setDatasetUploading] = useState(false);

  const [referenceImages, setReferenceImages] = useState<
    ReferenceImageAttachment[]
  >([]);

  const [modelCatalogue, setModelCatalogue] =
    useState<ModelCatalogueResponse | null>(null);
  const [modelCatalogueLoading, setModelCatalogueLoading] = useState(true);
  const [modelCatalogueError, setModelCatalogueError] = useState("");
  const [composerMenuOpen, setComposerMenuOpen] = useState(false);
  const composerMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!composerMenuOpen) return;

    const closeOnOutsideClick = (event: PointerEvent) => {
      const target = event.target;
      if (target instanceof Node && !composerMenuRef.current?.contains(target)) {
        setComposerMenuOpen(false);
      }
    };
    const closeOnEscape = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") setComposerMenuOpen(false);
    };

    document.addEventListener("pointerdown", closeOnOutsideClick);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutsideClick);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [composerMenuOpen]);

  const [modelSelection, setModelSelection] =
    useState<ModelSelection | null>(() => {
      try {
        const saved = localStorage.getItem(
          "market-intelligence:model-selection:v1",
        );

        if (!saved) return null;

        const parsed = JSON.parse(saved) as {
          provider?: string;
          modelId?: string;
        };

        if (
          ["groq", "ollama", "openai"].includes(parsed.provider ?? "") &&
          typeof parsed.modelId === "string"
        ) {
          return {
            provider: parsed.provider as ModelProvider,
            modelId: parsed.modelId,
          };
        }
      } catch {
        // Ignore invalid or inaccessible local preferences.
      }

      return null;
    });

  const [messages, setMessages] = useState<ChatMessage[]>([]);

  const [conversationId, setConversationId] = useState<string | null>(null);

  const [conversations, setConversations] = useState<
    ResearchConversationSummary[]
  >([]);

  const [historyQuery, setHistoryQuery] = useState("");
  const [historySearchOpen, setHistorySearchOpen] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState("");

  const [openConversationMenuId, setOpenConversationMenuId] =
    useState<string | null>(null);
  const [conversationMenuPosition, setConversationMenuPosition] =
    useState<ConversationMenuPosition | null>(null);
  const [editingConversationId, setEditingConversationId] =
    useState<string | null>(null);
  const [editingConversationTitle, setEditingConversationTitle] = useState("");
  const [savingConversationId, setSavingConversationId] =
    useState<string | null>(null);
  const [deletingConversationId, setDeletingConversationId] =
    useState<string | null>(null);

  const [cancellingAssistantId, setCancellingAssistantId] =
    useState<string | null>(null);

  const [editingUserMessageId, setEditingUserMessageId] =
    useState<string | null>(null);

  const [editingUserMessageDraft, setEditingUserMessageDraft] =
    useState("");

  const [loadingConversationId, setLoadingConversationId] = useState<
    string | null
  >(null);

  const [sending, setSending] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState("");
  const [composerError, setComposerError] = useState("");
  const [savingDashboardJobId, setSavingDashboardJobId] = useState<string | null>(null);
  const [dashboardSaveError, setDashboardSaveError] = useState("");

  useEffect(() => {
    const initialPrompt = new URLSearchParams(location.search).get("prompt");
    if (initialPrompt?.trim()) {
      setPrompt(initialPrompt.trim());
      setComposerError("");
    }
  }, [location.search]);

  useEffect(() => {
    let active = true;

    modelsApi
      .list()
      .then((catalogue) => {
        if (!active) return;

        setModelCatalogue(catalogue);
        setModelCatalogueError("");

        setModelSelection((current) => {
          const isSelectable = (
            provider: ModelProvider,
            modelId: string,
          ) => {
            const providerData = catalogue.providers.find(
              (item) => item.provider === provider,
            );

            return Boolean(
              providerData?.configured &&
                providerData.available &&
                providerData.models.some(
                  (model) =>
                    model.model_id === modelId &&
                    model.available &&
                    model.supports_research,
                ),
            );
          };

          if (current && !current.modelId) {
            const providerData = catalogue.providers.find(
              (item) => item.provider === current.provider,
            );
            const firstSupported = providerData?.models.find(
              (model) => model.available && model.supports_research,
            );
            if (providerData?.configured && providerData.available && firstSupported) {
              return {
                provider: current.provider,
                modelId: firstSupported.model_id,
              };
            }
          }

          if (
            current &&
            isSelectable(current.provider, current.modelId)
          ) {
            return current;
          }

          if (
            isSelectable(
              catalogue.default_provider,
              catalogue.default_model,
            )
          ) {
            return {
              provider: catalogue.default_provider,
              modelId: catalogue.default_model,
            };
          }

          for (const providerData of catalogue.providers) {
            if (!providerData.configured || !providerData.available) {
              continue;
            }

            const firstSupported = providerData.models.find(
              (model) => model.available && model.supports_research,
            );

            if (firstSupported) {
              return {
                provider: providerData.provider,
                modelId: firstSupported.model_id,
              };
            }
          }

          return null;
        });
      })
      .catch((error: unknown) => {
        if (!active) return;

        setModelCatalogueError(
          error instanceof Error
            ? error.message
            : "Unable to load available models.",
        );
      })
      .finally(() => {
        if (active) setModelCatalogueLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    try {
      if (modelSelection) {
        localStorage.setItem(
          "market-intelligence:model-selection:v1",
          JSON.stringify(modelSelection),
        );
      } else {
        localStorage.removeItem(
          "market-intelligence:model-selection:v1",
        );
      }
    } catch {
      // Model selection still works for the current session.
    }
  }, [modelSelection]);

  const selectedProviderCatalogue = modelCatalogue?.providers.find(
    (provider) => provider.provider === modelSelection?.provider,
  );

  const selectedModel = selectedProviderCatalogue?.models.find(
    (model) =>
      model.model_id === modelSelection?.modelId &&
      model.available &&
      model.supports_research,
  );

  const serverDefaultProvider = modelCatalogue?.providers.find(
    (provider) => provider.provider === modelCatalogue.default_provider,
  );

  const serverDefaultModel = serverDefaultProvider?.models.find(
    (model) =>
      model.model_id === modelCatalogue?.default_model &&
      model.available &&
      model.supports_research,
  );

  const effectiveSelectedModel = modelSelection
    ? selectedModel ?? null
    : serverDefaultModel ?? null;

  const activeAssistantMessage = [...messages]
    .reverse()
    .find(
      (message): message is AssistantMessage =>
        message.role === "assistant" &&
        (
          message.status === "submitting" ||
          message.status === "queued" ||
          message.status === "running"
        ),
    );

  const hasActiveResearch = Boolean(activeAssistantMessage);

  const promptRef = useRef<HTMLTextAreaElement>(null);
  const datasetInputRef = useRef<HTMLInputElement>(null);

  const referenceImagesRef = useRef<ReferenceImageAttachment[]>(referenceImages);

  useEffect(() => {
    referenceImagesRef.current = referenceImages;
  }, [referenceImages]);

  const bottomRef = useRef<HTMLDivElement>(null);
  const historyListRef = useRef<HTMLDivElement>(null);

  const eventSourcesRef = useRef<Map<string, EventSource>>(new Map());

  const messagesRef = useRef<Map<string, AssistantMessage>>(new Map());

  const stopRequestedAssistantIdRef = useRef<string | null>(null);

  const conversationLoadSequenceRef = useRef(0);

  const closeConversationMenu = useCallback(() => {
    setOpenConversationMenuId(null);
    setConversationMenuPosition(null);
  }, []);

  function toggleConversationMenu(
    id: string,
    trigger: HTMLButtonElement,
  ) {
    if (openConversationMenuId === id) {
      closeConversationMenu();
      return;
    }

    const rect = trigger.getBoundingClientRect();

    // Keep these dimensions aligned with .chat-history-menu-portal in CSS.
    const MENU_WIDTH = 168;
    const MENU_HEIGHT = 96;
    const GAP = 8;
    const EDGE = 12;

    const spaceBelow = window.innerHeight - rect.bottom - EDGE;
    const spaceAbove = rect.top - EDGE;
    const openAbove =
      spaceBelow < MENU_HEIGHT + GAP && spaceAbove > spaceBelow;

    const preferredTop = openAbove
      ? rect.top - MENU_HEIGHT - GAP
      : rect.bottom + GAP;

    const maxTop = Math.max(EDGE, window.innerHeight - MENU_HEIGHT - EDGE);
    const maxLeft = Math.max(EDGE, window.innerWidth - MENU_WIDTH - EDGE);

    const top = Math.max(
      EDGE,
      Math.min(preferredTop, maxTop),
    );
    const left = Math.max(
      EDGE,
      Math.min(rect.right - MENU_WIDTH, maxLeft),
    );

    setConversationMenuPosition({ top, left });
    setOpenConversationMenuId(id);
  }

  const displayName = user?.display_name || "Researcher";
  const email = user?.email || "";

  const initials = displayName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();

  const activeConversationTitle =
    conversations.find((conversation) => conversation.id === conversationId)?.title ||
    messages.find((message): message is UserMessage => message.role === "user")?.content
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 72) ||
    "New conversation";

  const filteredConversations = useMemo(() => {
    const query = historyQuery.trim().toLowerCase();

    if (!query) {
      return conversations;
    }

    return conversations.filter((conversation) =>
      conversation.title.toLowerCase().includes(query),
    );
  }, [conversations, historyQuery]);

  const menuConversation =
    conversations.find((conversation) => conversation.id === openConversationMenuId) ??
    null;

  // Refresh the conversation list after new jobs are submitted or completed.
  const refreshConversationList = useCallback(async () => {
    try {
      const data = await researchApi.listConversations();

      setConversations(data);
      setHistoryError("");
    } catch (error) {
      setHistoryError(
        error instanceof Error
          ? error.message
          : "Unable to load conversation history.",
      );
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  // Load conversation history when the workspace mounts.
  // State updates occur after the asynchronous request settles.
  useEffect(() => {
    let isActive = true;

    void researchApi
      .listConversations()
      .then((data) => {
        if (!isActive) {
          return;
        }

        setConversations(data);
        setHistoryError("");
      })
      .catch((error: unknown) => {
        if (!isActive) {
          return;
        }

        setHistoryError(
          error instanceof Error
            ? error.message
            : "Unable to load conversation history.",
        );
      })
      .finally(() => {
        if (isActive) {
          setHistoryLoading(false);
        }
      });

    return () => {
      isActive = false;
    };
  }, []);

  // Scroll to the latest message whenever the thread changes.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "end",
    });
  }, [messages]);

  // Keep the latest assistant messages available to SSE callbacks.
  useEffect(() => {
    const latest = new Map<string, AssistantMessage>();

    messages.forEach((message) => {
      if (message.role === "assistant") {
        latest.set(message.id, message);
      }
    });

    messagesRef.current = latest;
  }, [messages]);

  // Close all event streams when the workspace unmounts.
  useEffect(() => {
    const eventSources = eventSourcesRef.current;

    return () => {
      eventSources.forEach((source) => source.close());
      eventSources.clear();
    };
  }, []);

  // Release local preview URLs when the workspace unmounts.
  useEffect(() => {
    return () => {
      referenceImagesRef.current.forEach((attachment) => {
        URL.revokeObjectURL(attachment.previewUrl);
      });
    };
  }, []);

  // Dismiss the portal menu on outside interaction, Escape, resize, or scroll.
  // There is deliberately no full-screen backdrop: it would intercept wheel
  // and touch scrolling inside the conversation history panel.
  useEffect(() => {
    if (!openConversationMenuId) {
      return;
    }

    const handleKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        closeConversationMenu();
      }
    };

    const handleOutsidePointerDown = (event: globalThis.PointerEvent) => {
      const target = event.target;

      if (!(target instanceof Element)) {
        return;
      }

      // Keep the menu open when interacting with its trigger or its portal.
      if (
        target.closest(".chat-history-menu-portal") ||
        target.closest(".chat-history-menu-trigger")
      ) {
        return;
      }

      closeConversationMenu();
    };

    const closeForViewportChange = () => closeConversationMenu();

    const historyList = historyListRef.current;

    document.addEventListener("pointerdown", handleOutsidePointerDown);
    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("resize", closeForViewportChange);
    // Capture scroll events from nested scroll containers as well.
    window.addEventListener("scroll", closeForViewportChange, true);
    historyList?.addEventListener("scroll", closeForViewportChange);

    return () => {
      document.removeEventListener("pointerdown", handleOutsidePointerDown);
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("resize", closeForViewportChange);
      window.removeEventListener("scroll", closeForViewportChange, true);
      historyList?.removeEventListener("scroll", closeForViewportChange);
    };
  }, [openConversationMenuId, closeConversationMenu]);

  function updateAssistant(
    id: string,
    update: Partial<AssistantMessage>,
  ) {
    // Keep the event-handler ref synchronized immediately.
    // Multiple progress events can arrive before React commits a render.
    const currentAssistant = messagesRef.current.get(id);

    if (currentAssistant) {
      messagesRef.current.set(id, {
        ...currentAssistant,
        ...update,
      });
    }

    setMessages((current) =>
      current.map((message) => {
        if (message.id !== id || message.role !== "assistant") {
          return message;
        }

        return {
          ...message,
          ...update,
        };
      }),
    );
  }

  function closeResearchStreams() {
    eventSourcesRef.current.forEach((source) => source.close());
    eventSourcesRef.current.clear();
  }

  function startNewChat() {
    // Do not detach the UI while a submission is waiting for its
    // conversation ID.

    setEditingUserMessageId(null);
    setEditingUserMessageDraft("");
    if (sending) {
      return;
    }

    conversationLoadSequenceRef.current += 1;

    closeResearchStreams();
    closeConversationMenu();
    setEditingConversationId(null);
    setEditingConversationTitle("");

    setConversationId(null);
    setLoadingConversationId(null);

    messagesRef.current.clear();

    setMessages([]);
    setPrompt("");
    removeSelectedDataset();
    clearReferenceImages();
    setComposerError("");
    setHistoryError("");
    setMobileSidebarOpen(false);

    promptRef.current?.focus();
  }

  function selectSuggestion(value: string) {
    setPrompt(value);
    setComposerError("");
    promptRef.current?.focus();
  }

  async function retrieveCompletedReport(
    assistantId: string,
    jobId: string,
  ) {
    try {
      const job = await researchApi.getJob(jobId);
      if (job.status === "cancelled") {
        updateAssistant(assistantId, {
          status: "cancelled",
          statusMessage: messagesRef.current.get(assistantId)?.taskMode === "dashboard"
            ? "Dashboard generation was cancelled."
            : "Research was cancelled.",
          connection: "closed",
        });

        return;
      }

      if (job.status === "failed") {
        updateAssistant(assistantId, {
          status: "failed",
          error: job.error || "Research execution failed.",
          connection: "closed",
        });

        return;
      }

      const report = job.result?.report;
      const taskMode = job.result?.task_mode
        ?? messagesRef.current.get(assistantId)?.taskMode
        ?? "research";

      updateAssistant(assistantId, {
        status: "completed",

        report:
          typeof report === "string" && report.trim()
            ? report
            : undefined,

        visualizations: job.result?.visualizations ?? null,
        datasetId: job.result?.source_dataset_id ?? messagesRef.current.get(assistantId)?.datasetId ?? null,
        dashboardDesignSpec: job.result?.dashboard_design_spec ?? null,
        taskMode,
        dashboardSnapshot: job.result?.dashboard ?? null,

        uploadedDatasetAnalyticsPlan:
          job.result?.uploaded_dataset_analytics_plan ?? null,

        uploadedDatasetAnalytics:
          job.result?.uploaded_dataset_analytics ?? null,

        uploadedDatasetAnalyticsStatus:
          job.result?.uploaded_dataset_analytics_status ?? null,

        reportError:
          taskMode === "dashboard"
            ? undefined
            : typeof report === "string" && report.trim()
              ? undefined
              : "The job completed, but no report was returned.",

        connection: "closed",
      });
    } catch (error) {
      updateAssistant(assistantId, {
        status: "completed",

        reportError:
          error instanceof Error
            ? `Unable to retrieve the completed report: ${error.message}`
            : "Unable to retrieve the completed report.",

        connection: "closed",
      });
    }
  }

  async function retrieveFailedJob(
    assistantId: string,
    jobId: string,
    fallbackMessage: string,
  ) {
    try {
      const job = await researchApi.getJob(jobId);

      updateAssistant(assistantId, {
        status: "failed",
        error: job.error || fallbackMessage,
        connection: "closed",
      });
    } catch {
      updateAssistant(assistantId, {
        status: "failed",
        error: fallbackMessage,
        connection: "closed",
      });
    }
  }

  function connectToResearchEvents(
    assistantId: string,
    jobId: string,
    eventsUrl: string,
  ) {
    // Avoid creating duplicate EventSource connections.
    eventSourcesRef.current.get(assistantId)?.close();

    const source = new EventSource(
      researchApi.eventsUrl(eventsUrl),
      {
        withCredentials: true,
      },
    );

    eventSourcesRef.current.set(assistantId, source);

    // EventSource automatically sends Last-Event-ID on reconnection.
    // The backend resumes after that Redis Stream event ID.
    // De-duplicate events within this connection as an additional safeguard.
    const seenEventIds = new Set<string>();

    source.onopen = () => {
      console.info("[SSE] Connected", {
        jobId,
        readyState: source.readyState,
      });

      updateAssistant(assistantId, {
        connection: "connected",
      });
    };

    source.onerror = () => {
      console.warn("[SSE] Connection error", {
        jobId,
        readyState: source.readyState,
        reconnecting: source.readyState === EventSource.CONNECTING,
      });

      if (source.readyState === EventSource.CLOSED) {
        eventSourcesRef.current.delete(assistantId);

        updateAssistant(assistantId, {
          connection: "closed",
        });
      } else {
        updateAssistant(assistantId, {
          connection: "reconnecting",
        });
      }
    };

    function registerEvent(
      eventName: string,
      callback: (payload: ResearchEventPayload) => void,
    ) {
      const handler: EventListener = (event) => {
        const messageEvent = event as MessageEvent<string>;

        if (
          messageEvent.lastEventId &&
          seenEventIds.has(messageEvent.lastEventId)
        ) {
          return;
        }

        if (messageEvent.lastEventId) {
          seenEventIds.add(messageEvent.lastEventId);
        }

        callback(parseEventPayload(messageEvent.data));
      };

      source.addEventListener(eventName, handler);
    }

    registerEvent("queued", (payload) => {
      updateAssistant(assistantId, {
        status: "queued",
        statusMessage:
          payload.message || (messagesRef.current.get(assistantId)?.taskMode === "dashboard"
            ? "Dashboard request accepted and queued."
            : "Research job accepted and queued."),
      });
    });

    registerEvent("started", (payload) => {
      updateAssistant(assistantId, {
        status: "running",
        statusMessage:
          payload.message || (messagesRef.current.get(assistantId)?.taskMode === "dashboard"
            ? "Dashboard generation started."
            : "Research execution started."),
      });
    });

    registerEvent("progress", (payload) => {
      const previousProgress =
        messagesRef.current.get(assistantId)?.progress ?? [];

      updateAssistant(assistantId, {
        status: "running",

        progress: [
          ...previousProgress,
          {
            stage: payload.stage || (messagesRef.current.get(assistantId)?.taskMode === "dashboard" ? "dashboard" : "research"),
            message: payload.message || (messagesRef.current.get(assistantId)?.taskMode === "dashboard" ? "Dashboard stage updated." : "Research stage updated."),
          },
        ],
      });
    });

    registerEvent("report_started", () => {
      const previousProgress = messagesRef.current.get(assistantId)?.progress ?? [];
      updateAssistant(assistantId, {
        status: "running",
        report: "",
        statusMessage: "Writing your report from the completed analysis...",
        progress: [
          ...previousProgress,
          { stage: "report_generation", message: "Preparing the readable summary and interactive tables." },
        ],
      });
    });

    registerEvent("report_chunk", (payload) => {
      const currentReport = messagesRef.current.get(assistantId)?.report ?? "";
      if (!payload.chunk) return;
      updateAssistant(assistantId, {
        status: "running",
        report: currentReport + payload.chunk,
        statusMessage: "Your findings are being written below...",
      });
    });

    registerEvent("report_stream_complete", () => {
      updateAssistant(assistantId, {
        statusMessage: "Your report is ready; finalizing the results...",
      });
    });

    registerEvent("completed", () => {
      source.close();
      eventSourcesRef.current.delete(assistantId);

      updateAssistant(assistantId, {
        status: "completed",
        statusMessage: messagesRef.current.get(assistantId)?.taskMode === "dashboard"
          ? "Dashboard generation completed."
          : "Research execution completed.",
        connection: "closed",
      });

      void retrieveCompletedReport(assistantId, jobId);
      void refreshConversationList();
    });

    registerEvent("failed", (payload) => {
      source.close();
      eventSourcesRef.current.delete(assistantId);

      void retrieveFailedJob(
        assistantId,
        jobId,
        payload.message || "Research execution failed.",
      );

      void refreshConversationList();
    });

    registerEvent("cancelled", (payload) => {
      source.close();
      eventSourcesRef.current.delete(assistantId);

      updateAssistant(assistantId, {
        status: "cancelled",
        statusMessage: payload.message || "Research was cancelled.",
        connection: "closed",
      });

      void refreshConversationList();
    });
  }

  async function openConversation(id: string) {
    setEditingUserMessageId(null);
    setEditingUserMessageDraft("");
    if (sending || loadingConversationId) {
      return;
    }

    closeConversationMenu();
    setEditingConversationId(null);
    setEditingConversationTitle("");

    const requestSequence = ++conversationLoadSequenceRef.current;

    closeResearchStreams();

    setLoadingConversationId(id);
    removeSelectedDataset();
    clearReferenceImages();
    setHistoryError("");

    try {
      const conversation = await researchApi.getConversation(id);

      // Ignore stale responses if the user has changed the active request.
      if (requestSequence !== conversationLoadSequenceRef.current) {
        return;
      }

      const restoredMessages = toChatMessages(conversation.jobs);

      // Make restored assistant messages available to SSE handlers
      // immediately, before React commits the next render.
      messagesRef.current = new Map(
        restoredMessages
          .filter(
            (message): message is AssistantMessage =>
              message.role === "assistant",
          )
          .map((message) => [message.id, message]),
      );

      setMessages(restoredMessages);
      setConversationId(conversation.id);
      setPrompt("");
      setComposerError("");
      setMobileSidebarOpen(false);

      // Reconnect to jobs that are still running.
      for (const job of conversation.jobs) {
        if (job.status === "queued" || job.status === "running") {
          connectToResearchEvents(
            job.job_id,
            job.job_id,
            researchApi.jobEventsUrl(job.job_id),
          );
        }
      }
    } catch (error) {
      if (requestSequence === conversationLoadSequenceRef.current) {
        setHistoryError(
          error instanceof Error
            ? error.message
            : "Unable to open this conversation.",
        );
      }
    } finally {
      if (requestSequence === conversationLoadSequenceRef.current) {
        setLoadingConversationId(null);
      }
    }
  }

  function beginEditUserMessage(message: UserMessage) {
    const assistantMessage = messages.find(
      (item): item is AssistantMessage =>
        item.role === "assistant" &&
        item.id === message.assistantMessageId,
    );

    if (
      !assistantMessage ||
      ["submitting", "queued", "running"].includes(assistantMessage.status) ||
      hasActiveResearch ||
      sending
    ) {
      return;
    }

    setEditingUserMessageId(message.id);
    setEditingUserMessageDraft(message.content);
  }

  function cancelEditUserMessage() {
    setEditingUserMessageId(null);
    setEditingUserMessageDraft("");
  }

  async function cancelAssistantJob(
    assistantId: string,
    jobId: string,
  ) {
    setCancellingAssistantId(assistantId);

    updateAssistant(assistantId, {
      statusMessage: messagesRef.current.get(assistantId)?.taskMode === "dashboard"
        ? "Cancelling dashboard generation..."
        : "Cancelling your research request...",
    });

    try {
      const result = await researchApi.cancelJob(jobId);

      if (result.status === "cancelled") {
        eventSourcesRef.current.get(assistantId)?.close();
        eventSourcesRef.current.delete(assistantId);

        updateAssistant(assistantId, {
          status: "cancelled",
          statusMessage: messagesRef.current.get(assistantId)?.taskMode === "dashboard"
            ? "Dashboard generation was cancelled."
            : "Research was cancelled.",
          connection: "closed",
        });
      } else if (result.status === "completed") {
        await retrieveCompletedReport(assistantId, jobId);
      } else if (result.status === "failed") {
        await retrieveFailedJob(
          assistantId,
          jobId,
          "Research execution failed.",
        );
      } else {
        updateAssistant(assistantId, {
          status: result.status,
          statusMessage: "Checking the current research status...",
        });
      }

      void refreshConversationList();
    } catch (error) {
      updateAssistant(assistantId, {
        statusMessage:
          error instanceof Error
            ? `Unable to cancel research: ${error.message}`
            : "Unable to cancel research. Please try again.",
      });
    } finally {
      setCancellingAssistantId((current) =>
        current === assistantId ? null : current,
      );
    }
  }

  async function handleStopResearch() {
    const activeMessage = activeAssistantMessage;

    if (!activeMessage || cancellingAssistantId === activeMessage.id) {
      return;
    }

    if (!activeMessage.jobId) {
      // The submission request is still awaiting its job ID.
      // Cancel immediately after the backend accepts it.
      stopRequestedAssistantIdRef.current = activeMessage.id;
      setCancellingAssistantId(activeMessage.id);

      updateAssistant(activeMessage.id, {
        statusMessage: "Cancellation requested...",
      });

      return;
    }

    await cancelAssistantJob(
      activeMessage.id,
      activeMessage.jobId,
    );
  }

  function appendReferenceImages(files: File[], errors: string[]) {
    const availableSlots = Math.max(0, 5 - referenceImages.length);
    const acceptedImages = files.slice(0, availableSlots);

    if (files.length > availableSlots) {
      errors.push("You can attach a maximum of five reference images.");
    }

    const newAttachments: ReferenceImageAttachment[] = acceptedImages.map(
      (file) => ({
        id: crypto.randomUUID(),
        file,
        previewUrl: URL.createObjectURL(file),
      }),
    );

    if (newAttachments.length > 0) {
      setReferenceImages((current) => [...current, ...newAttachments]);
    }
  }

  function handleAttachmentFilesChange(
    event: ChangeEvent<HTMLInputElement>,
  ) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";

    if (files.length === 0) return;

    const errors: string[] = [];
    const imageFiles: File[] = [];
    let datasetCandidate: File | null = null;

    for (const file of files) {
      const extension = file.name.split(".").pop()?.toLowerCase();

      if (file.size === 0) {
        errors.push(`${file.name} is empty.`);
        continue;
      }

      if (extension === "csv" || extension === "xlsx") {
        if (selectedDatasetFile || datasetCandidate) {
          errors.push("Only one dataset can be attached at a time.");
          continue;
        }

        if (file.size > 50 * 1024 * 1024) {
          errors.push(`${file.name} exceeds the 50 MB dataset limit.`);
          continue;
        }

        datasetCandidate = file;
        continue;
      }

      if (["png", "jpg", "jpeg", "webp"].includes(extension ?? "")) {
        if (file.size > 10 * 1024 * 1024) {
          errors.push(`${file.name} exceeds the 10 MB image limit.`);
          continue;
        }

        imageFiles.push(file);
        continue;
      }

      errors.push(`Unsupported attachment: ${file.name}`);
    }

    if (datasetCandidate) {
      setSelectedDatasetFile(datasetCandidate);
      setUploadedDataset(null);
    }

    appendReferenceImages(imageFiles, errors);
    setComposerError(errors.join(" "));
  }

  function handleComposerPaste(
    event: ReactClipboardEvent<HTMLTextAreaElement>,
  ) {
    const imageItems = Array.from(event.clipboardData.items).filter(
      (item) => item.kind === "file" && item.type.startsWith("image/"),
    );

    if (imageItems.length === 0) return;

    event.preventDefault();

    const errors: string[] = [];
    const extensionByMime: Record<string, string> = {
      "image/png": "png",
      "image/jpeg": "jpg",
      "image/webp": "webp",
    };

    const imageFiles = imageItems.flatMap((item, index) => {
      const file = item.getAsFile();
      if (!file) return [];

      const extension = extensionByMime[file.type.toLowerCase()];
      if (!extension) {
        errors.push("Only PNG, JPG, JPEG and WebP screenshots are supported.");
        return [];
      }

      if (file.size === 0 || file.size > 10 * 1024 * 1024) {
        errors.push("Pasted images must be non-empty and no larger than 10 MB.");
        return [];
      }

      return [
        new File(
          [file],
          `pasted-image-${Date.now()}-${index + 1}.${extension}`,
          { type: file.type },
        ),
      ];
    });

    appendReferenceImages(imageFiles, errors);
    setComposerError(errors.join(" "));
  }

  function removeReferenceImage(id: string) {
    const attachment = referenceImages.find((item) => item.id === id);

    if (attachment) {
      URL.revokeObjectURL(attachment.previewUrl);
    }

    setReferenceImages((current) =>
      current.filter((item) => item.id !== id),
    );
  }

  function clearReferenceImages() {
    referenceImages.forEach((attachment) => {
      URL.revokeObjectURL(attachment.previewUrl);
    });
    setReferenceImages([]);
  }

  function removeSelectedDataset() {
    setSelectedDatasetFile(null);
    setUploadedDataset(null);
    setDatasetUploading(false);

    if (datasetInputRef.current) {
      datasetInputRef.current.value = "";
    }
  }

  async function submitQuestion(question: string) {
    const normalizedQuestion = question.trim();
    const taskMode = resolveTaskMode(normalizedQuestion);

    if (
      !normalizedQuestion ||
      sending ||
      loadingConversationId ||
      hasActiveResearch
    ) {
      return;
    }

    if (
      modelSelection &&
      (modelSelection.provider === "groq" || modelSelection.provider === "openai") &&
      (!selectedProviderCatalogue?.configured || !modelSelection.modelId || !selectedModel)
    ) {
      const providerName = modelSelection.provider === "groq" ? "Groq" : "OpenAI";
      setComposerMenuOpen(true);
      setComposerError(`Add your own ${providerName} API key in Settings to load models and start research.`);
      return;
    }

    setComposerError("");

    if (
      referenceImages.length > 0 &&
      (
        !effectiveSelectedModel ||
        !effectiveSelectedModel.capabilities.includes("vision")
      )
    ) {
      setComposerError(
        "The selected model does not support image input. Select a vision-capable research model to use visual references.",
      );
      return;
    }

    const assistantMessage: AssistantMessage = {
      id: createId(),
      role: "assistant",
      status: "submitting",
      progress: [],
      taskMode,
      statusMessage: taskMode === "dashboard" ? "Preparing your dashboard request..." : "Submitting your research question...",
      connection: "connecting",
    };

    const userMessage: UserMessage = {
      id: createId(),
      role: "user",
      content: normalizedQuestion,
      assistantMessageId: assistantMessage.id,
    };

    messagesRef.current.set(
      assistantMessage.id,
      assistantMessage,
    );

    setMessages((current) => [
      ...current,
      userMessage,
      assistantMessage,
    ]);

    setSending(true);

    try {
      let datasetId = uploadedDataset?.dataset_id;

      // Upload and validate the selected dataset before creating the job.
      if (selectedDatasetFile && !datasetId) {
        setDatasetUploading(true);

        updateAssistant(assistantMessage.id, {
          statusMessage: "Uploading and validating your dataset...",
        });

        try {
          const upload = await datasetsApi.upload(selectedDatasetFile);

          setUploadedDataset(upload);
          datasetId = upload.dataset_id;
        } finally {
          setDatasetUploading(false);
        }
      }

      const referenceImageIds: string[] = [];

      for (let index = 0; index < referenceImages.length; index += 1) {
        const attachment = referenceImages[index];
        let imageId = attachment.serverImageId;

        if (!imageId) {
          updateAssistant(assistantMessage.id, {
            statusMessage:
              `Uploading visual reference ${index + 1}/${referenceImages.length}: ` +
              attachment.file.name,
          });

          const upload = await referenceImagesApi.upload(attachment.file);
          imageId = upload.image_id;

          // Preserve successful uploads so a failed submission can be retried
          // without uploading those same images again.
          setReferenceImages((current) =>
            current.map((item) =>
              item.id === attachment.id
                ? { ...item, serverImageId: imageId }
                : item,
            ),
          );
        }

        referenceImageIds.push(imageId);
      }

      updateAssistant(assistantMessage.id, {
        statusMessage: taskMode === "dashboard" ? "Starting dashboard generation..." : "Submitting your research question...",
      });

      const accepted = await researchApi.submit({
        question: normalizedQuestion,
        task_mode: taskMode,
        conversation_id: conversationId ?? undefined,
        ...(datasetId ? { dataset_id: datasetId } : {}),
        ...(referenceImageIds.length > 0
          ? { reference_image_ids: referenceImageIds }
          : {}),
        ...(selectedModel
          ? {
              model_provider: selectedModel.provider,
              model_id: selectedModel.model_id,
            }
          : {}),
      });

      setPrompt((current) =>
        current === normalizedQuestion ? "" : current,
      );

      setConversationId(accepted.conversation_id);

      // Clear the attachment only after the research job is accepted.
      setSelectedDatasetFile(null);
      setUploadedDataset(null);
      clearReferenceImages();

      if (datasetInputRef.current) {
        datasetInputRef.current.value = "";
      }

      updateAssistant(assistantMessage.id, {
        status: "queued",
        jobId: accepted.job_id,
        datasetId: datasetId ?? null,
        statusMessage: taskMode === "dashboard"
          ? "Dashboard request accepted. Preparing the data and layout."
          : "Research job accepted and queued.",
      });

      void refreshConversationList();

      connectToResearchEvents(
        assistantMessage.id,
        accepted.job_id,
        accepted.events_url,
      );

      if (
        stopRequestedAssistantIdRef.current === assistantMessage.id
      ) {
        stopRequestedAssistantIdRef.current = null;

        await cancelAssistantJob(
          assistantMessage.id,
          accepted.job_id,
        );
      }
    } catch (error) {
      updateAssistant(assistantMessage.id, {
        status: "failed",
        error:
          error instanceof Error
            ? error.message
            : "Unable to submit the research question.",
        connection: "closed",
      });

      setComposerError(
        error instanceof Error
          ? error.message
          : "Unable to upload the dataset or submit the research question.",
      );

      if (
        stopRequestedAssistantIdRef.current === assistantMessage.id
      ) {
        stopRequestedAssistantIdRef.current = null;
        setCancellingAssistantId(null);
      }
    } finally {
      setSending(false);
    }
  }

  async function handleSend() {
    const question = prompt.trim();

    if (!question || sending || loadingConversationId) {
      return;
    }

    await submitQuestion(question);
  }

  async function handleResubmitEditedMessage() {
    const question = editingUserMessageDraft.trim();
    const userMessageId = editingUserMessageId;

    if (
      !question ||
      !userMessageId ||
      sending ||
      loadingConversationId ||
      hasActiveResearch
    ) {
      return;
    }

    const userMessage = messages.find(
      (message): message is UserMessage =>
        message.role === "user" && message.id === userMessageId,
    );

    if (!userMessage) {
      setComposerError("Unable to find the message you want to edit.");
      return;
    }

    const assistantMessage = messages.find(
      (message): message is AssistantMessage =>
        message.role === "assistant" &&
        message.id === userMessage.assistantMessageId,
    );

    if (!assistantMessage?.jobId) {
      setComposerError("Unable to identify the original research job.");
      return;
    }

    const originalQuestion = userMessage.content;
    const previousAssistantMessage = { ...assistantMessage };
    const originalJobId = assistantMessage.jobId;

    setComposerError("");
    setSending(true);

    // Close any remaining stream for the previous, terminal execution.
    eventSourcesRef.current.get(assistantMessage.id)?.close();
    eventSourcesRef.current.delete(assistantMessage.id);

    // Update the existing user message, preserving its ID and position.
    setMessages((current) =>
      current.map((message) =>
        message.role === "user" && message.id === userMessageId
          ? { ...message, content: question }
          : message,
      ),
    );

    // Reset the existing assistant message for the new execution.
    updateAssistant(assistantMessage.id, {
      status: "submitting",
      jobId: undefined,
      progress: [],
      statusMessage: "Submitting your revised research question...",
      report: undefined,
      visualizations: null,
      reportError: undefined,
      error: undefined,
      connection: "connecting",
    });

    try {
      const accepted = await researchApi.reviseJob(
        originalJobId,
        question,
      );

      setConversationId(accepted.conversation_id);

      // Keep the same assistant message ID, but attach the new job ID.
      updateAssistant(assistantMessage.id, {
        status: "queued",
        jobId: accepted.job_id,
        statusMessage: "Revised research job accepted and queued.",
        connection: "connecting",
      });

      cancelEditUserMessage();

      void refreshConversationList();

      connectToResearchEvents(
        assistantMessage.id,
        accepted.job_id,
        accepted.events_url,
      );
    } catch (error) {
      // Restore the original question if the revision was not accepted.
      setMessages((current) =>
        current.map((message) =>
          message.role === "user" && message.id === userMessageId
            ? { ...message, content: originalQuestion }
            : message,
        ),
      );

      // Restore the previous assistant response and status.
      updateAssistant(assistantMessage.id, previousAssistantMessage);

      setComposerError(
        error instanceof Error
          ? error.message
          : "Unable to revise the research question.",
      );
    } finally {
      setSending(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (hasActiveResearch) {
      void handleStopResearch();
      return;
    }

    void handleSend();
  }

  function handleComposerKeyDown(
    event: KeyboardEvent<HTMLTextAreaElement>,
  ) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();

      if (hasActiveResearch) {
        void handleStopResearch();
        return;
      }

      void handleSend();
    }
  }

  async function handleLogout() {
    setLoggingOut(true);
    setLogoutError("");

    closeResearchStreams();

    try {
      await logout();
      navigate("/login", {
        replace: true,
      });
    } catch (error) {
      setLogoutError(
        error instanceof Error
          ? error.message
          : "Unable to sign out.",
      );

      setLoggingOut(false);
    }
  }

  function beginRenameConversation(
    conversation: ResearchConversationSummary,
  ) {
    closeConversationMenu();
    setEditingConversationId(conversation.id);
    setEditingConversationTitle(conversation.title);
    setHistoryError("");
  }

  function cancelRenameConversation() {
    setEditingConversationId(null);
    setEditingConversationTitle("");
    setHistoryError("");
  }

  async function saveRenameConversation(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    const id = editingConversationId;
    const title = editingConversationTitle.trim().replace(/\s+/g, " ");

    if (!id) {
      return;
    }

    if (!title) {
      setHistoryError("Please enter a conversation title.");
      return;
    }

    if (title.length > 80) {
      setHistoryError("Conversation titles cannot exceed 80 characters.");
      return;
    }

    setSavingConversationId(id);
    setHistoryError("");

    try {
      const updated = await researchApi.renameConversation(id, title);

      setConversations((current) =>
        current.map((conversation) =>
          conversation.id === id ? updated : conversation,
        ),
      );

      setEditingConversationId(null);
      setEditingConversationTitle("");
    } catch (error) {
      setHistoryError(
        error instanceof Error
          ? error.message
          : "Unable to rename conversation.",
      );
    } finally {
      setSavingConversationId(null);
    }
  }

  async function handleDeleteConversation(
    conversation: ResearchConversationSummary,
  ) {
    closeConversationMenu();

    const confirmed = window.confirm(
      `Delete "${conversation.title}" and all its research history? This action cannot be undone.`,
    );

    if (!confirmed) {
      return;
    }

    const id = conversation.id;

    setDeletingConversationId(id);
    setHistoryError("");

    try {
      await researchApi.deleteConversation(id);

      // Invalidate any pending conversation load before clearing the active view.
      if (conversationId === id || loadingConversationId === id) {
        conversationLoadSequenceRef.current += 1;
      }

      if (conversationId === id) {
        setEditingUserMessageId(null);
        setEditingUserMessageDraft("");
        closeResearchStreams();
        messagesRef.current.clear();
        setMessages([]);
        setConversationId(null);
        setPrompt("");
        setComposerError("");
        setMobileSidebarOpen(false);
      }

      if (loadingConversationId === id) {
        setLoadingConversationId(null);
      }

      setConversations((current) =>
        current.filter((item) => item.id !== id),
      );

      if (editingConversationId === id) {
        setEditingConversationId(null);
        setEditingConversationTitle("");
      }
    } catch (error) {
      setHistoryError(
        error instanceof Error
          ? error.message
          : "Unable to delete conversation.",
      );
    } finally {
      setDeletingConversationId(null);
    }
  }

  async function saveResearchDashboard(jobId: string) {
    if (savingDashboardJobId) return;
    setSavingDashboardJobId(jobId);
    setDashboardSaveError("");
    try {
      const dashboard = await dashboardsApi.create(jobId);
      navigate(`/dashboards/${encodeURIComponent(dashboard.id)}`);
    } catch (error) {
      setDashboardSaveError(
        error instanceof Error ? error.message : "Unable to save this dashboard.",
      );
    } finally {
      setSavingDashboardJobId(null);
    }
  }

  function renderAssistantMessage(message: AssistantMessage) {
    const isActive =
      message.status === "submitting" ||
      message.status === "queued" ||
      message.status === "running";

    const hasVisualizations = Boolean(
      (message.visualizations?.charts.length ?? 0) > 0 ||
      (message.visualizations?.warnings.length ?? 0) > 0,
    );

    const hasUploadedDatasetAnalytics = Boolean(
      message.uploadedDatasetAnalytics,
    );

    return (
      <article
        className="chat-assistant-message"
        key={message.id}
      >
        <div className="chat-assistant-avatar">
          <Sparkles size={17} />
        </div>

        <div className="chat-assistant-content">
          <div className="chat-assistant-heading">
            <strong>{message.taskMode === "dashboard" ? "MarketLens AI DASHBOARD BUILDER" : "MARKETLENS AI RESEARCH AGENT"}</strong>

            <span
              className={`chat-result-status ${message.status}`}
            >
              {message.status === "submitting" && "Submitting"}
              {message.status === "queued" && "Queued"}
              {message.status === "running" && (message.taskMode === "dashboard" ? "Building dashboard" : "Researching")}
              {message.status === "completed" && "Completed"}
              {message.status === "failed" && "Failed"}
              {message.status === "cancelled" && "Cancelled"}
            </span>
          </div>

          {isActive && (
            <div className="chat-execution-card">
              <div className="chat-execution-header">
                <span className="chat-execution-indicator">
                  <LoaderCircle size={15} />
                </span>

                <div>
                  <strong>
                    {message.status === "queued"
                      ? (message.taskMode === "dashboard" ? "Waiting for the dashboard builder" : "Waiting for a worker")
                      : message.status === "submitting"
                        ? (message.taskMode === "dashboard" ? "Preparing dashboard generation" : "Sending research request")
                        : (message.taskMode === "dashboard" ? "Building your dashboard" : "Research in progress")}
                  </strong>

                  <span>
                    {message.statusMessage ||
                      (message.taskMode === "dashboard" ? "Preparing your dashboard workflow." : "Preparing your research workflow.")}
                  </span>
                </div>
              </div>

              {message.progress.length > 0 && (
                <div className="chat-progress-list">
                  {message.progress.map((item, index) => (
                    <div
                      className="chat-progress-item"
                      key={`${message.id}-${index}`}
                    >
                      <CheckCircle2 size={15} />

                      <div>
                        <strong>{formatStage(item.stage)}</strong>
                        <span>{item.message}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {message.connection === "reconnecting" && (
                <div className="chat-connection-notice">
                  {message.taskMode === "dashboard"
                    ? "Reconnecting to dashboard generation updates. The job continues independently."
                    : "Reconnecting to live research updates. The backend job continues independently."}
                </div>
              )}
            </div>
          )}

          {isActive && message.taskMode !== "dashboard" && message.report && (
            <div className="chat-report chat-report-live">
              <div className="chat-report-heading">
                <span className="chat-report-heading-title">
                  <LoaderCircle size={16} className="spin" />
                  Preparing your research report
                </span>
              </div>
              <ResearchReportPanel report={message.report} streaming />
            </div>
          )}

          {message.status === "completed" && (
            <>
              {message.taskMode === "dashboard" ? (
                message.dashboardSnapshot ? (
                  <DashboardResultPanel
                    snapshot={message.dashboardSnapshot}
                    saving={savingDashboardJobId === message.jobId}
                    saveError={dashboardSaveError}
                    onSave={message.jobId ? () => void saveResearchDashboard(message.jobId!) : undefined}
                  />
                ) : (
                  <div className="chat-report-error" role="alert">
                    <CircleAlert size={16} />
                    {message.reportError || "The dashboard job completed, but no dashboard layout was returned."}
                  </div>
                )
              ) : (
                message.report || hasVisualizations || hasUploadedDatasetAnalytics ? (
                  <div className="chat-report">
                    <div className="chat-report-heading">
                      <span className="chat-report-heading-title">
                        <CheckCircle2 size={17} />
                        {message.report ? "Research report" : hasUploadedDatasetAnalytics ? "Dataset analysis" : "Research visualizations"}
                      </span>
                    </div>
                    {message.report && <ResearchReportPanel report={message.report} />}
                    <UploadedDatasetAnalyticsPanel
                      analytics={message.uploadedDatasetAnalytics}
                      plan={message.uploadedDatasetAnalyticsPlan}
                      status={message.uploadedDatasetAnalyticsStatus}
                    />
                    <ResearchVisualizationsPanel
                      visualizations={message.visualizations}
                      designSpec={message.dashboardDesignSpec}
                      selectedDatasetId={message.datasetId}
                    />
                  </div>
                ) : (
                  <div className="chat-report-error" role="alert">
                    <CircleAlert size={16} />
                    {message.reportError || "The research completed, but the report is not available."}
                  </div>
                )
              )}
            </>
          )}

          {message.status === "failed" && (
            <div
              className="chat-research-error"
              role="alert"
            >
              <CircleAlert size={17} />

              <div>
                <strong>{message.taskMode === "dashboard" ? "Dashboard could not be generated" : "Research could not be completed"}</strong>

                <span>
                  {message.error || "An unexpected error occurred."}
                </span>
              </div>
            </div>
          )}
        </div>
      </article>
    );
  }

  return (
    <div
      className={`chat-app ${sidebarCollapsed ? "is-collapsed" : ""} ${mobileSidebarOpen ? "mobile-sidebar-open" : ""
        }`}
    >
      {menuConversation && conversationMenuPosition &&
        createPortal(
          <div
            className="chat-history-menu chat-history-menu-portal"
            role="menu"
            aria-label={`Actions for ${menuConversation.title}`}
            style={{
              top: conversationMenuPosition.top,
              left: conversationMenuPosition.left,
            }}
          >
            <button
              type="button"
              role="menuitem"
              onClick={() => beginRenameConversation(menuConversation)}
            >
              <Pencil size={14} />
              <span>Rename</span>
            </button>

            <button
              type="button"
              role="menuitem"
              className="delete-action"
              onClick={() => void handleDeleteConversation(menuConversation)}
            >
              <Trash2 size={14} />
              <span>Delete</span>
            </button>
          </div>,
          document.body,
        )}

      {mobileSidebarOpen && (
        <button
          type="button"
          className="chat-sidebar-backdrop"
          aria-label="Close sidebar"
          onClick={() => setMobileSidebarOpen(false)}
        />
      )}

      <aside className="chat-sidebar">
        <div className="chat-sidebar-header">
          <div className="chat-brand">
            <span className="chat-brand-icon">
              <Activity size={20} />
            </span>

            <span className="chat-brand-copy">
              <strong>MarketLens AI</strong>
              <small>MARKET INTELLIGENCE</small>
            </span>
          </div>

          <div className="chat-sidebar-header-actions">
            <button
              type="button"
              className="chat-desktop-toggle"
              onClick={() => {
                setSidebarCollapsed((value) => !value);
                setHistorySearchOpen(false);
                setHistoryQuery("");
              }}
              aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {sidebarCollapsed ? (
                <PanelLeftOpen size={18} />
              ) : (
                <PanelLeftClose size={18} />
              )}
            </button>

            <button
              type="button"
              className={`chat-sidebar-search-toggle ${historySearchOpen ? "active" : ""}`}
              onClick={() => {
                if (historySearchOpen) setHistoryQuery("");
                setHistorySearchOpen((open) => !open);
              }}
              aria-label={historySearchOpen ? "Close conversation search" : "Search conversations"}
              aria-expanded={historySearchOpen}
              title="Search conversations"
            >
              <Search size={17} />
            </button>

            <button
              type="button"
              className="chat-mobile-close"
              onClick={() => setMobileSidebarOpen(false)}
              aria-label="Close sidebar"
              title="Close sidebar"
            >
              <X size={18} />
            </button>
          </div>
        </div>



        <button
          type="button"
          className="chat-new-button"
          onClick={startNewChat}
          disabled={sending || loadingConversationId !== null}
        >
          <Plus size={18} />
          <span>New chat</span>
        </button>

        <button
          type="button"
          className="chat-dashboard-nav-button"
          onClick={() => navigate("/dashboards")}
          title="Saved dashboards"
          aria-label="Saved dashboards"
        >
          <LayoutDashboard size={16} />
          <span>Saved dashboards</span>
        </button>

        {historySearchOpen && !sidebarCollapsed && (
          <label className="chat-sidebar-search">
            <Search size={16} />

            <input
              autoFocus
              type="search"
              placeholder="Search conversations"
              aria-label="Search conversations"
              value={historyQuery}
              onChange={(event) => setHistoryQuery(event.target.value)}
            />

            <button
              type="button"
              className="chat-sidebar-search-close"
              aria-label="Close conversation search"
              onClick={() => {
                setHistoryQuery("");
                setHistorySearchOpen(false);
              }}
            >
              <X size={14} />
            </button>
          </label>
        )}

        <div className="chat-sidebar-section">
          <div className="chat-sidebar-section-heading">
            YOUR CONVERSATIONS
          </div>

          {historyLoading && conversations.length === 0 && (
            <div className="chat-history-feedback">
              Loading conversations...
            </div>
          )}

          {historyError && (
            <div
              className="chat-history-feedback"
              role="alert"
            >
              {historyError}
            </div>
          )}

          {!historyLoading && filteredConversations.length === 0 && (
            <div className="chat-empty-history">
              <span className="chat-empty-icon">
                <MessageSquare size={19} />
              </span>

              <strong>
                {historyQuery.trim()
                  ? "No matching conversations"
                  : "No conversations yet"}
              </strong>

              <span>
                {historyQuery.trim()
                  ? "Try a different search term."
                  : "Your saved research sessions will appear here."}
              </span>
            </div>
          )}

          {filteredConversations.length > 0 && (
            <div className="chat-history-list" ref={historyListRef}>
              {filteredConversations.map((conversation) => {
                const isActive = conversation.id === conversationId;
                const isEditing = conversation.id === editingConversationId;
                const isDeleting = conversation.id === deletingConversationId;
                const isSaving = conversation.id === savingConversationId;
                const menuIsOpen = conversation.id === openConversationMenuId;

                return (
                  <div className="chat-history-row" key={conversation.id}>
                    {isEditing ? (
                      <form
                        className="chat-history-rename-form"
                        onSubmit={(event) => void saveRenameConversation(event)}
                      >
                        <input
                          autoFocus
                          aria-label="Conversation title"
                          maxLength={80}
                          value={editingConversationTitle}
                          disabled={isSaving}
                          onChange={(event) =>
                            setEditingConversationTitle(event.target.value)
                          }
                          onKeyDown={(event) => {
                            if (event.key === "Escape") {
                              cancelRenameConversation();
                            }
                          }}
                        />
                        <button
                          type="submit"
                          title="Save title"
                          aria-label="Save title"
                          disabled={isSaving || !editingConversationTitle.trim()}
                        >
                          {isSaving ? (
                            <LoaderCircle
                              size={14}
                              className="chat-history-loading"
                            />
                          ) : (
                            <Check size={14} />
                          )}
                        </button>
                        <button
                          type="button"
                          title="Cancel rename"
                          aria-label="Cancel rename"
                          onClick={cancelRenameConversation}
                          disabled={isSaving}
                        >
                          <X size={14} />
                        </button>
                      </form>
                    ) : (
                      <>
                        <button
                          type="button"
                          className={`chat-history-item ${isActive ? "active" : ""}`}
                          onClick={() => void openConversation(conversation.id)}
                          disabled={
                            sending ||
                            loadingConversationId !== null ||
                            isDeleting
                          }
                          aria-current={isActive ? "page" : undefined}
                          title={conversation.title}
                        >
                          {loadingConversationId === conversation.id ? (
                            <LoaderCircle
                              size={15}
                              className="chat-history-loading"
                            />
                          ) : (
                            <MessageSquare size={15} />
                          )}
                          <ConversationTitle title={conversation.title} />
                        </button>

                        <div className="chat-history-menu-wrap">
                          <button
                            type="button"
                            className="chat-history-menu-trigger"
                            aria-label={`Actions for ${conversation.title}`}
                            aria-haspopup="menu"
                            aria-expanded={menuIsOpen}
                            disabled={isDeleting}
                            onClick={(event) =>
                              toggleConversationMenu(
                                conversation.id,
                                event.currentTarget,
                              )
                            }
                          >
                            {isDeleting ? (
                              <LoaderCircle
                                size={15}
                                className="chat-history-loading"
                              />
                            ) : (
                              <MoreHorizontal size={17} />
                            )}
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="chat-sidebar-footer">
          <div className="chat-account-wrap">
            <button
              type="button"
              className={`chat-user chat-user-trigger ${accountMenuOpen ? "active" : ""}`}
              onClick={() => setAccountMenuOpen((open) => !open)}
              aria-haspopup="menu"
              aria-expanded={accountMenuOpen}
              aria-label={`Account menu for ${displayName}`}
              title={displayName}
            >
              <span className="chat-avatar">
                {user?.avatar_data_url ? (
                  <img src={user.avatar_data_url} alt="" />
                ) : (
                  initials || "U"
                )}
              </span>
              <span className="chat-user-details">
                <strong>{displayName}</strong>
                <span>{email}</span>
              </span>
              <ChevronUp className="chat-user-chevron" size={15} />
            </button>

            {accountMenuOpen && (
              <div className="chat-account-menu" role="menu" aria-label="Account options">
                <div className="chat-account-menu-heading">
                  <strong>{displayName}</strong>
                  <span>{email}</span>
                </div>
                <button type="button" role="menuitem" onClick={() => { setAccountMenuOpen(false); navigate("/profile"); }}>
                  <UserRound size={15} /><span>Profile</span>
                </button>
                <button type="button" role="menuitem" onClick={() => { setAccountMenuOpen(false); navigate("/settings"); }}>
                  <Settings size={15} /><span>Settings</span>
                </button>
                <div className="chat-account-menu-divider" />
                <button type="button" role="menuitem" className="logout-action" onClick={() => void handleLogout()} disabled={loggingOut}>
                  {loggingOut ? <LoaderCircle size={15} className="chat-history-loading" /> : <LogOut size={15} />}
                  <span>{loggingOut ? "Signing out…" : "Log out"}</span>
                </button>
              </div>
            )}
          </div>

          {logoutError && (
            <p className="chat-error" role="alert">{logoutError}</p>
          )}

        </div>
      </aside>

      <main className="chat-main">
        <header className="chat-topbar">
          <div className="chat-topbar-left">
            <button
              type="button"
              className="chat-mobile-toggle"
              onClick={() => setMobileSidebarOpen(true)}
              aria-label="Open sidebar"
            >
              <Menu size={20} />
            </button>

            <span className="chat-topbar-divider" />

            <div className="chat-current-workspace">
              <span className="chat-workspace-icon">
                <Sparkles size={15} />
              </span>

              <span className="chat-conversation-heading" title={activeConversationTitle}>
                {activeConversationTitle}
              </span>
            </div>
          </div>
        </header>

        <section
          className={`chat-stage ${messages.length > 0 ? "has-messages" : ""
            }`}
        >
          <div className="chat-ambient-glow chat-ambient-one" />
          <div className="chat-ambient-glow chat-ambient-two" />

          {messages.length === 0 ? (
            <div className="chat-welcome">
              <div className="chat-welcome-icon">
                <Sparkles size={22} />
              </div>

              <div className="chat-welcome-eyebrow">
                YOUR AI RESEARCH ASSISTANT
              </div>

              <h1>
                Think deeper.
                <br />
                <span>Discover more.</span>
              </h1>

              <p className="chat-welcome-description">
                Ask complex questions about your business, datasets and
                markets. Bring together quantitative analysis and external
                research to find answers backed by evidence.
              </p>

              <div className="chat-suggestion-heading">
                <span>START WITH A RESEARCH IDEA</span>
                <span className="chat-suggestion-line" />
              </div>

              <div className="chat-suggestion-grid">
                {suggestions.map((suggestion) => {
                  const Icon = suggestion.icon;

                  return (
                    <button
                      type="button"
                      key={suggestion.title}
                      className="chat-suggestion-card"
                      onClick={() =>
                        selectSuggestion(suggestion.prompt)
                      }
                    >
                      <div className="chat-suggestion-card-top">
                        <span className="chat-suggestion-icon">
                          <Icon size={19} />
                        </span>

                        <span className="chat-suggestion-category">
                          {suggestion.category}
                        </span>
                      </div>

                      <strong>{suggestion.title}</strong>

                      <span className="chat-suggestion-description">
                        {suggestion.description}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="chat-thread">
              {messages.map((message) => {
                if (message.role === "assistant") {
                  return renderAssistantMessage(message);
                }

                const assistantMessage = messages.find(
                  (item): item is AssistantMessage =>
                    item.role === "assistant" &&
                    item.id === message.assistantMessageId,
                );

                const isEditing = editingUserMessageId === message.id;

                const canEdit =
                  Boolean(assistantMessage) &&
                  ["completed", "failed", "cancelled"].includes(
                    assistantMessage?.status ?? "",
                  ) &&
                  !hasActiveResearch &&
                  !sending;

                return (
                  <article
                    className="chat-user-message"
                    key={message.id}
                  >
                    <div className="chat-user-message-main">
                      {isEditing ? (
                        <div className="chat-user-message-editor">
                          <textarea
                            value={editingUserMessageDraft}
                            onChange={(event) =>
                              setEditingUserMessageDraft(event.target.value)
                            }
                            onKeyDown={(event) => {
                              if (
                                event.key === "Enter" &&
                                !event.shiftKey
                              ) {
                                event.preventDefault();
                                void handleResubmitEditedMessage();
                              }
                            }}
                            rows={3}
                            maxLength={5000}
                            aria-label="Edit your research question"
                            autoFocus
                          />

                          <div className="chat-user-message-edit-actions">
                            <button
                              type="button"
                              className="chat-message-cancel-button"
                              onClick={cancelEditUserMessage}
                              disabled={sending}
                            >
                              <X size={14} />
                              Cancel
                            </button>

                            <button
                              type="button"
                              className="chat-message-send-button"
                              onClick={() =>
                                void handleResubmitEditedMessage()
                              }
                              disabled={
                                !editingUserMessageDraft.trim() ||
                                sending ||
                                hasActiveResearch
                              }
                            >
                              {sending ? (
                                <LoaderCircle
                                  size={14}
                                  className="chat-spinner"
                                />
                              ) : (
                                <ArrowUp size={14} />
                              )}
                              Send
                            </button>
                          </div>
                        </div>
                      ) : (
                        <>
                          <div className="chat-user-message-bubble">
                            {message.content}
                          </div>

                          {canEdit && (
                            <button
                              type="button"
                              className="chat-user-message-edit-trigger"
                              onClick={() => beginEditUserMessage(message)}
                              aria-label="Edit message"
                              title="Edit message"
                            >
                              <Pencil size={13} />
                              Edit
                            </button>
                          )}
                        </>
                      )}
                    </div>

                    <div className="chat-user-message-avatar">
                      {initials || "U"}
                    </div>
                  </article>
                );
              })}

              <div ref={bottomRef} />
            </div>
          )}

          <div className="chat-composer-area">
            {composerError && (
              <div className="chat-notice" role="alert">
                {composerError}
              </div>
            )}

            {loadingConversationId && (
              <div className="chat-notice" role="status">
                <LoaderCircle
                  size={14}
                  className="chat-history-loading"
                />

                Loading saved conversation...
              </div>
            )}

            <form
              className="chat-composer"
              onSubmit={handleSubmit}
            >
              <div className="chat-composer-top">
                <span className="chat-composer-label">
                  <span className="chat-composer-label-dot" />
                  MESSAGE MARKETLENS AI
                </span>

                <span className="chat-composer-hint">
                  Research with data and evidence
                </span>
              </div>

              {(selectedDatasetFile || referenceImages.length > 0) && (
                <div className="chat-attachments-tray">
                  {selectedDatasetFile && (
                    <div className="chat-dataset-attachment">
                      <div className="chat-dataset-file-icon">
                        <FileSpreadsheet size={15} />
                      </div>

                      <div className="chat-dataset-file-info">
                        <strong>{selectedDatasetFile.name}</strong>
                        <span>
                          {uploadedDataset
                            ? `${uploadedDataset.row_count.toLocaleString()} rows · Uploaded`
                            : `${(selectedDatasetFile.size / (1024 * 1024)).toFixed(2)} MB`}
                        </span>
                      </div>

                      {datasetUploading && (
                        <LoaderCircle size={14} className="chat-spinner" />
                      )}

                      {!sending && (
                        <button
                          type="button"
                          className="chat-dataset-remove"
                          onClick={removeSelectedDataset}
                          aria-label="Remove dataset"
                        >
                          <X size={14} />
                        </button>
                      )}
                    </div>
                  )}

                  {referenceImages.map((attachment) => (
                    <div
                      className="chat-reference-image-attachment"
                      key={attachment.id}
                    >
                      <img
                        src={attachment.previewUrl}
                        alt={`Reference image: ${attachment.file.name}`}
                      />

                      <div className="chat-dataset-file-info">
                        <strong>{attachment.file.name}</strong>
                        <span>
                          {attachment.serverImageId
                            ? "Uploaded · Visual reference"
                            : `${(attachment.file.size / (1024 * 1024)).toFixed(2)} MB · Visual reference`}
                        </span>
                      </div>

                      {!sending && (
                        <button
                          type="button"
                          className="chat-dataset-remove"
                          onClick={() => removeReferenceImage(attachment.id)}
                          aria-label={`Remove ${attachment.file.name}`}
                        >
                          <X size={14} />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}

              <textarea
                ref={promptRef}
                value={prompt}
                onChange={(event) => {
                  setPrompt(event.target.value);
                  setComposerError("");
                }}
                onKeyDown={handleComposerKeyDown}
                onPaste={handleComposerPaste}
                placeholder="Ask a question, explore a trend or investigate a market..."
                rows={3}
                aria-label="Research question"
                disabled={loadingConversationId !== null}
              />

              <input
                ref={datasetInputRef}
                type="file"
                accept=".csv,.xlsx,.png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
                multiple
                className="chat-file-input"
                onChange={handleAttachmentFilesChange}
                disabled={
                  sending ||
                  loadingConversationId !== null ||
                  hasActiveResearch
                }
              />

              <div className="chat-composer-bottom">
                <div className="chat-composer-left-actions">
                  <div className="chat-add-menu" ref={composerMenuRef}>
                    <button
                      type="button"
                      className="chat-add-button"
                      onClick={() =>
                        setComposerMenuOpen((current) => !current)
                      }
                      disabled={
                        sending ||
                        loadingConversationId !== null ||
                        hasActiveResearch
                      }
                      aria-label="Add files or configure the model"
                      aria-expanded={composerMenuOpen}
                      aria-haspopup="true"
                    >
                      <Plus size={18} />
                    </button>

                    {composerMenuOpen && (
                      <div
                        className="chat-add-popover"
                        role="group"
                        aria-label="Composer options"
                      >
                        <button
                          type="button"
                          className="chat-menu-attach-button"
                          onClick={() => {
                            setComposerMenuOpen(false);
                            datasetInputRef.current?.click();
                          }}
                        >
                          <Paperclip size={15} />
                          Attach files
                          <span>CSV, XLSX, PNG, JPG, WebP</span>
                        </button>

                        <div className="chat-menu-divider" />

                        <label className="chat-model-field">
                          <span>Provider</span>
                          <select
                            value={modelSelection?.provider ?? ""}
                            onChange={(event) => {
                              if (event.target.value === "") {
                                setModelSelection(null);
                                setComposerError("");
                                return;
                              }

                              const provider = modelCatalogue?.providers.find(
                                (item) =>
                                  item.provider === event.target.value,
                              );
                              if (!provider) return;

                              if (!provider.configured) {
                                setModelSelection({
                                  provider: provider.provider,
                                  modelId: "",
                                });
                                setComposerError("");
                                return;
                              }

                              const firstModel = provider.models.find(
                                (model) =>
                                  model.available &&
                                  model.supports_research &&
                                  (
                                    referenceImages.length === 0 ||
                                    model.capabilities.includes("vision")
                                  ),
                              );

                              if (!firstModel) {
                                setComposerError(
                                  "This provider has no available research model compatible with the current attachments.",
                                );
                                return;
                              }

                              setComposerError("");
                              setModelSelection({
                                provider: provider.provider,
                                modelId: firstModel.model_id,
                              });
                            }}
                            disabled={
                              modelCatalogueLoading ||
                              sending ||
                              hasActiveResearch
                            }
                            aria-label="Model provider"
                          >
                            <option value="">Use server default</option>
                            {(modelCatalogue?.providers ?? []).map(
                              (provider) => (
                                <option
                                  key={provider.provider}
                                  value={provider.provider}
                                  disabled={
                                    provider.configured &&
                                    (
                                      !provider.available ||
                                      !provider.models.some(
                                        (model) =>
                                          model.available &&
                                          model.supports_research &&
                                          (
                                            referenceImages.length === 0 ||
                                            model.capabilities.includes("vision")
                                          ),
                                      )
                                    )
                                  }
                                >
                                  {provider.provider === "openai"
                                    ? "OpenAI"
                                    : provider.provider.charAt(0).toUpperCase() +
                                      provider.provider.slice(1)}
                                  {!provider.configured
                                    ? " · API key required"
                                    : !provider.available
                                      ? " · Unavailable"
                                      : ""}
                                </option>
                              ),
                            )}
                          </select>
                        </label>

                        {modelSelection &&
                          modelSelection.modelId &&
                          selectedProviderCatalogue?.configured && (
                          <label className="chat-model-field">
                            <span>Model</span>
                            <select
                              value={modelSelection.modelId}
                              onChange={(event) =>
                                setModelSelection({
                                  ...modelSelection,
                                  modelId: event.target.value,
                                })
                              }
                              disabled={
                                modelCatalogueLoading ||
                                sending ||
                                hasActiveResearch
                              }
                              aria-label="Research model"
                            >
                              {selectedProviderCatalogue.models.map((model) => {
                                const needsVision =
                                  referenceImages.length > 0;
                                const disabled =
                                  !model.available ||
                                  !model.supports_research ||
                                  (
                                    needsVision &&
                                    !model.capabilities.includes("vision")
                                  );

                                const reason = !model.available
                                  ? model.disabled_reason || "Unavailable"
                                  : !model.supports_research
                                    ? model.disabled_reason ||
                                      "Research unsupported"
                                    : needsVision &&
                                        !model.capabilities.includes("vision")
                                      ? "Vision required"
                                      : "";

                                return (
                                  <option
                                    key={model.model_id}
                                    value={model.model_id}
                                    disabled={disabled}
                                  >
                                    {model.display_name}
                                    {reason ? ` · ${reason}` : ""}
                                  </option>
                                );
                              })}
                            </select>
                          </label>
                        )}

                        {modelSelection &&
                          (modelSelection.provider === "groq" || modelSelection.provider === "openai") &&
                          selectedProviderCatalogue &&
                          !selectedProviderCatalogue.configured && (
                            <div className="chat-model-key-prompt" role="status">
                              <KeyRound size={16} />
                              <div>
                                <strong>{modelSelection.provider === "groq" ? "Groq" : "OpenAI"} API key required</strong>
                                <span>Add your own API key in Settings to load this provider’s available models.</span>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setComposerMenuOpen(false);
                                    navigate("/settings");
                                  }}
                                >
                                  Open Settings
                                </button>
                              </div>
                            </div>
                          )}

                        {modelCatalogueLoading && (
                          <span className="chat-model-status">
                            Loading model catalogue...
                          </span>
                        )}

                        {modelCatalogueError && (
                          <span className="chat-model-status is-error">
                            {modelCatalogueError}
                          </span>
                        )}

                        {referenceImages.length > 0 &&
                          effectiveSelectedModel &&
                          !effectiveSelectedModel.capabilities.includes("vision") && (
                            <span className="chat-model-status is-error">
                              Select a vision-capable model for image references.
                            </span>
                          )}
                      </div>
                    )}
                  </div>

                  <span className="chat-composer-shortcut">
                    <kbd>Enter</kbd> to send
                    <span>·</span>
                    <kbd>Shift + Enter</kbd> for a new line
                  </span>
                </div>

                <button
                  type="submit"
                  className={`chat-send-button ${hasActiveResearch ? "is-stop" : ""}`}
                  disabled={
                    loadingConversationId !== null ||
                    (
                      hasActiveResearch
                        ? cancellingAssistantId === activeAssistantMessage?.id
                        : !prompt.trim() || sending
                    )
                  }
                  aria-label={
                    hasActiveResearch
                      ? "Stop research"
                      : "Send research question"
                  }
                  title={
                    hasActiveResearch
                      ? "Stop research"
                      : "Send research question"
                  }
                >
                  {cancellingAssistantId === activeAssistantMessage?.id &&
                  hasActiveResearch ? (
                    <LoaderCircle size={18} className="chat-spinner" />
                  ) : hasActiveResearch ? (
                    <Square size={16} fill="currentColor" />
                  ) : (
                    <ArrowUp size={19} />
                  )}
                </button>
              </div>
            </form>

            <div className="chat-disclaimer">
              <ShieldCheck size={13} />
              Research is grounded in available data and cited evidence.
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}