import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertCircle,
  BookOpen,
  Bot,
  Loader2,
  MessageSquarePlus,
  Send,
  Settings2,
  Sparkles,
  Square,
  Trash2,
  User,
} from "lucide-react";
import { PanelCard } from "../ui/Card";
import { ModalDrawer } from "../ui/ModalDrawer";
import { EmptyState, LoadingState } from "../ui/StateViews";
import { StatusBadge } from "../ui/StatusBadge";
import {
  createConversation,
  deleteConversation,
  fetchConversationDetail,
  fetchConversations,
  fetchPromptPresets,
  streamConversationMessage,
  updateConversation,
} from "../../services/ai";
import { fetchLlmProviders } from "../../services/llm";
import { listRagCollections, type RagCitationResult } from "../../services/rag";
import type {
  AIConversationRecord,
  AIMessageRecord,
  RagMetaPayload,
  SystemPromptPreset,
} from "../../types/ai";

function getCitationPage(cit: RagCitationResult): number | null {
  if (typeof cit.page_number === "number" && Number.isFinite(cit.page_number)) {
    return cit.page_number;
  }
  const match = (cit.snippet || "").match(/\[Page\s+(\d+)\]/i);
  if (!match) return null;
  const parsed = Number.parseInt(match[1], 10);
  return Number.isFinite(parsed) ? parsed : null;
}

function uniqueCitations(list: RagCitationResult[]): RagCitationResult[] {
  const bestByKey = new Map<string, RagCitationResult>();
  for (const cit of list) {
    const docKey = cit.document_id || cit.document_title;
    if (!docKey) continue;
    const pageNum = getCitationPage(cit);
    const key = `${docKey}::${pageNum ?? "all"}`;
    const existing = bestByKey.get(key);
    if (!existing || (cit.score ?? 0) > (existing.score ?? 0)) {
      bestByKey.set(key, cit);
    }
  }
  return Array.from(bestByKey.values()).sort(
    (a, b) => (b.score ?? 0) - (a.score ?? 0)
  );
}

function formatCitationLabel(cit: RagCitationResult, index: number): string {
  const pageNum = getCitationPage(cit);
  return pageNum !== null
    ? `[${index + 1}] ${cit.document_title} (p. ${pageNum})`
    : `[${index + 1}] ${cit.document_title}`;
}

function CitationPills({
  citations,
  onSelect,
}: {
  citations: RagCitationResult[];
  onSelect: (cit: RagCitationResult) => void;
}) {
  const deduped = uniqueCitations(citations);
  if (deduped.length === 0) return null;
  return (
    <div className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-slate-800/70 pt-2">
      {deduped.map((cit, idx) => {
        const pageNum = getCitationPage(cit);
        const key = `${cit.document_id || cit.document_title}-${pageNum ?? "all"}`;
        return (
          <button
            key={key}
            type="button"
            onClick={() => onSelect(cit)}
            className="inline-flex items-center gap-1 rounded-md border border-cyan-500/35 bg-cyan-950/30 px-2 py-0.5 font-mono text-[10px] text-cyan-200 transition hover:border-cyan-400 hover:bg-cyan-900/40"
          >
            <BookOpen className="h-2.5 w-2.5" />
            {formatCitationLabel(cit, idx)}
          </button>
        );
      })}
    </div>
  );
}
import type { LLMProvidersResponse } from "../../types/platform";

export function AIChatPanel() {
  const [providers, setProviders] = useState<LLMProvidersResponse | null>(null);
  const [presets, setPresets] = useState<SystemPromptPreset[]>([]);
  const [conversations, setConversations] = useState<AIConversationRecord[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<AIMessageRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);

  const [prompt, setPrompt] = useState("");
  const [lastPrompt, setLastPrompt] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [streamingText, setStreamingText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [showConfig, setShowConfig] = useState(false);

  const [draftPresetId, setDraftPresetId] = useState("general_assistant");
  const [draftSystemPrompt, setDraftSystemPrompt] = useState("");
  const [draftModel, setDraftModel] = useState("gemini-helium");
  const [draftMaxTokens, setDraftMaxTokens] = useState("4096");
  const [useRag, setUseRag] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem("rk_neural_use_rag") === "true";
    } catch {
      return false;
    }
  });
  const [collections, setCollections] = useState<string[]>(["General"]);
  const [selectedCollection, setSelectedCollection] = useState<string>("");
  const [streamingRagMeta, setStreamingRagMeta] = useState<RagMetaPayload | null>(null);
  const [inspectedCitation, setInspectedCitation] = useState<RagCitationResult | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const skipNextLoadRef = useRef<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  const activeConv = conversations.find((c) => c.id === activeConvId) ?? null;

  const scrollToBottom = useCallback(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages.length, streamingText, scrollToBottom]);

  useEffect(() => {
    let mounted = true;
    async function bootstrap() {
      setLoading(true);
      try {
        const [provData, presetData, convData, colData] = await Promise.all([
          fetchLlmProviders(),
          fetchPromptPresets(),
          fetchConversations(30, 0),
          listRagCollections().catch(() => ["General"]),
        ]);
        if (!mounted) return;
        setProviders(provData);
        setPresets(presetData);
        setConversations(convData.items);
        setCollections(colData);
        if (provData.active_model) {
          setDraftModel(provData.active_model);
        }
        if (convData.items.length > 0) {
          setActiveConvId(convData.items[0].id);
        }
        if (presetData.length > 0) {
          setDraftPresetId(presetData[0].id);
          setDraftSystemPrompt(presetData[0].system_prompt);
        }
      } catch (err: unknown) {
        if (!mounted) return;
        setError(
          err instanceof Error
            ? err.message
            : "Failed to initialize AI Workspace."
        );
      } finally {
        if (mounted) setLoading(false);
      }
    }
    void bootstrap();
    return () => {
      mounted = false;
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!activeConvId) {
      setMessages([]);
      return;
    }
    if (skipNextLoadRef.current === activeConvId) {
      skipNextLoadRef.current = null;
      return;
    }
    let mounted = true;
    async function loadDetail() {
      setLoadingMessages(true);
      try {
        const detail = await fetchConversationDetail(activeConvId!);
        if (!mounted) return;
        setMessages(
          detail.messages.filter(
            (m) => !(m.role === "assistant" && m.status === "streaming" && !m.content)
          )
        );
        setDraftPresetId(detail.preset_id ?? "general_assistant");
        setDraftSystemPrompt(detail.system_prompt);
        setDraftModel(detail.model);
        setDraftMaxTokens(String(detail.max_tokens));
      } catch (err: unknown) {
        if (!mounted) return;
        setError(
          err instanceof Error ? err.message : "Failed to load conversation."
        );
      } finally {
        if (mounted) setLoadingMessages(false);
      }
    }
    void loadDetail();
    return () => {
      mounted = false;
    };
  }, [activeConvId]);

  const handleNewConversation = async () => {
    setError(null);
    try {
      const created = await createConversation({
        preset_id: draftPresetId,
        provider: providers?.active_provider ?? "gemini",
        model: draftModel.trim() || "gemini-helium",
        system_prompt: draftSystemPrompt.trim() || undefined,
        max_tokens: Number.parseInt(draftMaxTokens, 10) || 4096,
      });
      setConversations((prev) => [created, ...prev]);
      setActiveConvId(created.id);
      setMessages([]);
      return created;
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to create conversation."
      );
      return null;
    }
  };

  const handleDeleteConversation = async (id: string) => {
    setError(null);
    try {
      await deleteConversation(id);
      setConversations((prev) => {
        const remaining = prev.filter((c) => c.id !== id);
        if (activeConvId === id) {
          setActiveConvId(remaining[0]?.id ?? null);
        }
        return remaining;
      });
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to delete conversation."
      );
    }
  };

  const handleApplyConfig = async () => {
    if (!activeConvId) return;
    setError(null);
    try {
      const updated = await updateConversation(activeConvId, {
        preset_id: draftPresetId,
        system_prompt: draftSystemPrompt.trim(),
        model: draftModel.trim() || "gemini-helium",
        max_tokens: Number.parseInt(draftMaxTokens, 10) || 4096,
      });
      setConversations((prev) =>
        prev.map((c) => (c.id === updated.id ? updated : c))
      );
      setShowConfig(false);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to update configuration."
      );
    }
  };

  const handleStopStreaming = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
  };

  const handleSend = async (event: FormEvent) => {
    event.preventDefault();
    const content = prompt.trim();
    if (!content || streaming) return;
    setError(null);

    let targetId = activeConvId;
    if (!targetId) {
      const created = await handleNewConversation();
      if (!created) return;
      skipNextLoadRef.current = created.id;
      targetId = created.id;
    }

    setPrompt("");
    setLastPrompt(content);
    setStreaming(true);
    setStreamingText("");
    setStreamingRagMeta(null);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamConversationMessage(
        targetId,
        {
          content,
          model: draftModel.trim() || undefined,
          max_tokens: Number.parseInt(draftMaxTokens, 10) || 4096,
          use_rag: useRag,
          collection_name: useRag && selectedCollection ? selectedCollection : undefined,
          rag_top_k: 4,
          rag_token_budget: 1500,
        },
        {
          onUserMessage: (userMsg) => {
            setMessages((prev) =>
              prev.some((m) => m.id === userMsg.id) ? prev : [...prev, userMsg]
            );
          },
          onCitations: (meta) => {
            setStreamingRagMeta(meta);
          },
          onStart: (meta) => {
            setConversations((prev) =>
              prev.map((c) =>
                c.id === meta.conversation_id
                  ? { ...c, title: meta.title, model: meta.model, provider: meta.provider }
                  : c
              )
            );
          },
          onDelta: (delta) => {
            setStreamingText((prev) => prev + delta);
          },
          onDone: ({ assistant_message, conversation }) => {
            setStreamingText("");
            setStreamingRagMeta(null);
            setMessages((prev) =>
              prev.some((m) => m.id === assistant_message.id)
                ? prev.map((m) => (m.id === assistant_message.id ? assistant_message : m))
                : [...prev, assistant_message]
            );
            setConversations((prev) =>
              prev.map((c) => (c.id === conversation.id ? conversation : c))
            );
          },
          onError: (err) => {
            setError(`${err.code}: ${err.message}`);
            setStreamingText("");
            setStreamingRagMeta(null);
          },
        },
        controller.signal
      );
    } catch (err: unknown) {
      if ((err as { name?: string })?.name !== "AbortError") {
        setError(
          err instanceof Error ? err.message : "AI streaming request failed."
        );
      }
      setStreamingText("");
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  if (loading) {
    return <LoadingState message="Initializing Phase 4 AI Workspace..." />;
  }

  const isProviderReady = Boolean(providers?.ready);
  const geminiDesc = providers?.providers.find((p) => p.id === "gemini");

  return (
    <div className="space-y-4">
      {!isProviderReady && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-amber-500/35 bg-amber-950/25 px-4 py-3 text-xs text-amber-100"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <div className="space-y-1">
            <p className="font-semibold text-amber-200">
              Gemini API Key Not Configured — Real AI Calls Disabled
            </p>
            <p className="text-amber-100/80">
              Add your Google Gemini API key to{" "}
              <code className="rounded bg-obsidian-950 px-1.5 py-0.5 font-mono text-[11px] text-cyan-300">
                backend/.env
              </code>{" "}
              (<code className="font-mono text-[11px]">GEMINI_API_KEY</code>) and
              restart the backend. Primary model:{" "}
              <code className="font-mono text-[11px] text-cyan-300">
                {geminiDesc?.default_model ?? "gemini-helium"}
              </code>
              . No mock responses are generated.
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Left: Persisted Conversations Sidebar */}
        <PanelCard
          className="xl:col-span-3"
          title="Conversations"
          subtitle={`${conversations.length} stored in PostgreSQL`}
          action={
            <button
              type="button"
              onClick={() => void handleNewConversation()}
              className="inline-flex items-center gap-1 rounded-lg border border-blue-500/40 bg-blue-500/15 px-2.5 py-1 text-[11px] font-medium text-cyan-200 transition hover:bg-blue-500/25"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
              New
            </button>
          }
        >
          {conversations.length === 0 ? (
            <EmptyState
              title="No Conversations"
              description="Start a new conversation to persist prompts and AI responses in PostgreSQL."
            />
          ) : (
            <div className="max-h-[520px] space-y-2 overflow-y-auto pr-1">
              {conversations.map((conv) => {
                const isActive = conv.id === activeConvId;
                return (
                  <div
                    key={conv.id}
                    className={`group flex items-start justify-between gap-2 rounded-lg border p-2.5 transition ${
                      isActive
                        ? "border-blue-500/50 bg-blue-500/10"
                        : "border-slate-800/80 bg-obsidian-950/60 hover:border-slate-700"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setActiveConvId(conv.id)}
                      className="min-w-0 flex-1 text-left"
                    >
                      <p className="truncate text-xs font-medium text-slate-100">
                        {conv.title}
                      </p>
                      <p className="mt-1 truncate font-mono text-[10px] text-slate-500">
                        {conv.model} · {conv.total_tokens} tok
                      </p>
                    </button>
                    <button
                      type="button"
                      aria-label={`Delete conversation ${conv.title}`}
                      onClick={() => void handleDeleteConversation(conv.id)}
                      className="rounded p-1 text-slate-500 opacity-70 hover:text-rose-300 hover:opacity-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </PanelCard>

        {/* Right: Real-Time Streaming Chat Studio */}
        <PanelCard
          glass
          className="flex min-h-[600px] flex-col xl:col-span-9"
          title={activeConv ? activeConv.title : "AI Assistant Studio"}
          subtitle={
            isProviderReady
              ? `Live · ${providers?.active_provider ?? "gemini"} / ${draftModel}`
              : `Unconfigured · ${geminiDesc?.default_model ?? "gemini-helium"}`
          }
          action={
            <div className="flex items-center gap-2">
              <StatusBadge
                variant={isProviderReady ? "healthy" : "standby"}
                label={isProviderReady ? "GEMINI READY" : "KEY REQUIRED"}
              />
              <button
                type="button"
                onClick={() => setShowConfig((v) => !v)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1 text-[11px] text-slate-300 hover:border-blue-500/40 hover:text-white"
              >
                <Settings2 className="h-3.5 w-3.5" />
                Model & Prompt
              </button>
            </div>
          }
        >
          {showConfig && (
            <div className="mb-4 space-y-3 rounded-xl border border-slate-800 bg-obsidian-950/90 p-3.5">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <div>
                  <label
                    htmlFor="ai-preset"
                    className="mb-1 block text-[11px] font-medium text-slate-300"
                  >
                    System Prompt Preset
                  </label>
                  <select
                    id="ai-preset"
                    value={draftPresetId}
                    onChange={(e) => {
                      const nextId = e.target.value;
                      setDraftPresetId(nextId);
                      const found = presets.find((p) => p.id === nextId);
                      if (found) setDraftSystemPrompt(found.system_prompt);
                    }}
                    className="w-full rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-xs text-white outline-none focus:border-blue-500/60"
                  >
                    {presets.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="ai-model"
                    className="mb-1 block text-[11px] font-medium text-slate-300"
                  >
                    Model ID
                  </label>
                  <input
                    id="ai-model"
                    type="text"
                    value={draftModel}
                    onChange={(e) => setDraftModel(e.target.value)}
                    className="w-full rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 font-mono text-xs text-cyan-200 outline-none focus:border-blue-500/60"
                  />
                </div>

                <div>
                  <label
                    htmlFor="ai-max-tokens"
                    className="mb-1 block text-[11px] font-medium text-slate-300"
                  >
                    Max Output Tokens
                  </label>
                  <input
                    id="ai-max-tokens"
                    type="number"
                    min={128}
                    max={65536}
                    value={draftMaxTokens}
                    onChange={(e) => setDraftMaxTokens(e.target.value)}
                    className="w-full rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 font-mono text-xs text-white outline-none focus:border-blue-500/60"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="ai-system-prompt"
                  className="mb-1 block text-[11px] font-medium text-slate-300"
                >
                  System Prompt
                </label>
                <textarea
                  id="ai-system-prompt"
                  rows={3}
                  value={draftSystemPrompt}
                  onChange={(e) => setDraftSystemPrompt(e.target.value)}
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-900 px-3 py-2 text-xs text-slate-100 outline-none focus:border-blue-500/60"
                />
              </div>

              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowConfig(false)}
                  className="rounded-lg border border-slate-700 px-3 py-1 text-[11px] text-slate-300"
                >
                  Close
                </button>
                {activeConvId && (
                  <button
                    type="button"
                    onClick={() => void handleApplyConfig()}
                    className="rounded-lg border border-blue-500/40 bg-blue-600 px-3 py-1 text-[11px] font-semibold text-white hover:bg-blue-500"
                  >
                    Apply to Thread
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Message Stream */}
          <div className="flex-1 space-y-4 overflow-y-auto rounded-xl border border-slate-800/70 bg-obsidian-950/60 p-4">
            {loadingMessages ? (
              <LoadingState message="Loading conversation history..." />
            ) : messages.length === 0 && !streamingText ? (
              <div className="flex h-full min-h-[300px] flex-col items-center justify-center text-center">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-500/10 text-cyan-300">
                  <Sparkles className="h-5 w-5" />
                </div>
                <p className="mt-3 text-sm font-semibold text-white">
                  RK-NEURAL OS Streaming Studio
                </p>
                <p className="mt-1 max-w-md text-xs text-slate-400">
                  Powered by the official Google Gen AI SDK ({draftModel}). Every
                  prompt and response persists to PostgreSQL with multi-turn
                  context management.
                </p>
              </div>
            ) : (
              <>
                {messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`flex gap-3 ${
                      msg.role === "user" ? "justify-end" : "justify-start"
                    }`}
                  >
                    {msg.role !== "user" && (
                      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-500/15 text-cyan-300">
                        <Bot className="h-4 w-4" />
                      </div>
                    )}
                    <div
                      className={`max-w-[80%] rounded-xl border px-3.5 py-2.5 text-xs leading-relaxed ${
                        msg.role === "user"
                          ? "border-blue-500/40 bg-blue-600/20 text-white"
                          : msg.status === "failed"
                            ? "border-rose-500/35 bg-rose-950/30 text-rose-200"
                            : "border-slate-800 bg-obsidian-900/90 text-slate-100"
                      }`}
                    >
                      <div className="whitespace-pre-wrap break-words">
                        {msg.content || msg.error_message || ""}
                      </div>
                      {msg.role === "assistant" &&
                        Array.isArray(msg.metadata_json?.citations) && (
                          <CitationPills
                            citations={msg.metadata_json.citations as RagCitationResult[]}
                            onSelect={setInspectedCitation}
                          />
                        )}
                    </div>
                    {msg.role === "user" && (
                      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-slate-700 bg-slate-800 text-slate-200">
                        <User className="h-4 w-4" />
                      </div>
                    )}
                  </div>
                ))}

                {streamingText && (
                  <div className="flex justify-start gap-3">
                    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-cyan-500/40 bg-cyan-500/15 text-cyan-300">
                      <Bot className="h-4 w-4 animate-pulse" />
                    </div>
                    <div className="max-w-[80%] rounded-xl border border-cyan-500/30 bg-obsidian-900/90 px-3.5 py-2.5 text-xs leading-relaxed text-slate-100">
                      <div className="whitespace-pre-wrap break-words">
                        {streamingText}
                      </div>
                      {streamingRagMeta && (
                        <CitationPills
                          citations={streamingRagMeta.citations}
                          onSelect={setInspectedCitation}
                        />
                      )}
                    </div>
                  </div>
                )}
              </>
            )}
            <div ref={endRef} />
          </div>

          {error && (
            <div
              role="alert"
              className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-2 text-xs text-rose-200"
            >
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
                <span>{error}</span>
              </div>
              {lastPrompt && !streaming && (
                <button
                  type="button"
                  onClick={() => {
                    setPrompt(lastPrompt);
                    setError(null);
                  }}
                  className="shrink-0 rounded-md border border-rose-400/40 bg-rose-500/20 px-2.5 py-1 text-[11px] font-medium text-rose-100 hover:bg-rose-500/30"
                >
                  Restore Prompt
                </button>
              )}
            </div>
          )}

          {/* Knowledge / RAG Controls */}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-obsidian-950/70 px-3 py-2 text-[11px]">
            <label className="inline-flex cursor-pointer items-center gap-2 text-slate-200">
              <input
                id="ai-rag-toggle"
                type="checkbox"
                checked={useRag}
                onChange={(e) => {
                  const next = e.target.checked;
                  setUseRag(next);
                  try {
                    window.localStorage.setItem("rk_neural_use_rag", String(next));
                  } catch {
                    // ignore storage errors
                  }
                }}
                className="h-3.5 w-3.5 rounded border-slate-600 bg-obsidian-900 accent-cyan-500"
              />
              <BookOpen className="h-3.5 w-3.5 text-cyan-400" />
              <span className="font-medium">Knowledge Base (RAG)</span>
              <StatusBadge
                variant={useRag ? "healthy" : "standby"}
                label={useRag ? "ON" : "OFF"}
              />
            </label>
            {useRag && (
              <div className="flex items-center gap-2">
                <span className="font-mono text-[10px] text-slate-400">
                  Collection:
                </span>
                <select
                  id="ai-rag-collection"
                  aria-label="Filter RAG collection"
                  value={selectedCollection}
                  onChange={(e) => setSelectedCollection(e.target.value)}
                  className="rounded-md border border-slate-700 bg-obsidian-900 px-2 py-1 font-mono text-[10px] text-cyan-200 outline-none focus:border-cyan-500/60"
                >
                  <option value="">All Collections</option>
                  {collections.map((col) => (
                    <option key={col} value={col}>
                      {col}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {/* Prompt Composer */}
          <form onSubmit={handleSend} className="mt-2 flex gap-2">
            <textarea
              id="ai-prompt-input"
              rows={2}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void handleSend(e);
                }
              }}
              placeholder="Ask RK-NEURAL OS anything... (Enter to send, Shift+Enter for newline)"
              className="flex-1 resize-none rounded-xl border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60"
            />
            {streaming ? (
              <button
                type="button"
                onClick={handleStopStreaming}
                className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-600/80 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-500"
              >
                <Square className="h-3.5 w-3.5" />
                Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={!prompt.trim()}
                className="inline-flex items-center gap-1.5 rounded-xl border border-blue-500/40 bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-2 text-xs font-semibold text-white shadow-glow transition hover:brightness-110 disabled:opacity-50"
              >
                {streaming ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Send className="h-3.5 w-3.5" />
                )}
                Send
              </button>
            )}
          </form>
        </PanelCard>
      </div>

      <ModalDrawer
        open={Boolean(inspectedCitation)}
        onClose={() => setInspectedCitation(null)}
        title={inspectedCitation?.document_title ?? "Source Citation"}
        subtitle={
          inspectedCitation
            ? (() => {
                const pageNum = getCitationPage(inspectedCitation);
                return pageNum !== null
                  ? `${inspectedCitation.file_name} · Page ${pageNum} · ${inspectedCitation.collection_name}`
                  : `${inspectedCitation.file_name} · ${inspectedCitation.collection_name}`;
              })()
            : undefined
        }
      >
        {inspectedCitation && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap gap-2">
              <StatusBadge variant="info" label={inspectedCitation.category} />
              {getCitationPage(inspectedCitation) !== null && (
                <StatusBadge
                  variant="healthy"
                  label={`Page ${getCitationPage(inspectedCitation)}`}
                />
              )}
            </div>
            <div className="rounded-lg border border-slate-800 bg-obsidian-950/80 p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
                Source Excerpt
              </p>
              <p className="mt-2 whitespace-pre-wrap leading-relaxed text-slate-200">
                {inspectedCitation.snippet.replace(/^\[Page\s+\d+\]\s*/i, "")}
              </p>
            </div>
          </div>
        )}
      </ModalDrawer>
    </div>
  );
}
