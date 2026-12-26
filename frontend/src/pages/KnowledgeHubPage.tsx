import { useEffect, useRef, useState, type ChangeEvent, type DragEvent } from "react";
import {
  BookOpen,
  FileText,
  FolderKanban,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { PanelCard } from "../components/ui/Card";
import { ModalDrawer } from "../components/ui/ModalDrawer";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/StateViews";
import { StatusBadge } from "../components/ui/StatusBadge";
import { usePlatform } from "../context/PlatformContext";
import {
  fetchRagStatus,
  reindexDocument,
  searchRag,
  uploadDocumentFile,
  type RagSearchResponse,
  type RagStatus,
} from "../services/rag";
import type { DocumentRecord, KnowledgeCategory } from "../types/platform";

const CATEGORIES: ("All" | KnowledgeCategory)[] = [
  "All",
  "Architecture",
  "Research",
  "Specifications",
  "Runbooks",
  "Datasets",
];

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function KnowledgeHubPage() {
  const { documents, dataLoading, createDocumentMeta, removeDocument, refreshAllData } =
    usePlatform();
  const [search, setSearch] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<
    "All" | KnowledgeCategory
  >("All");
  const [uploadCategory, setUploadCategory] =
    useState<KnowledgeCategory>("Specifications");
  const [collectionName, setCollectionName] = useState("General");
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [ingestNotice, setIngestNotice] = useState<string | null>(null);
  const [inspectedDoc, setInspectedDoc] = useState<DocumentRecord | null>(null);
  const [ragStatus, setRagStatus] = useState<RagStatus | null>(null);
  const [ragQuery, setRagQuery] = useState("");
  const [ragResult, setRagResult] = useState<RagSearchResponse | null>(null);
  const [ragBusy, setRagBusy] = useState(false);
  const [reindexBusy, setReindexBusy] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    void fetchRagStatus().then(setRagStatus).catch(() => {});
  }, [documents.length]);

  useEffect(() => {
    const hasProcessing = documents.some(
      (d) =>
        (d as { indexing_status?: string }).indexing_status === "processing" ||
        (d as { indexing_status?: string }).indexing_status === "pending"
    );
    if (!hasProcessing) return;
    const timer = window.setInterval(() => {
      void refreshAllData();
      void fetchRagStatus().then(setRagStatus).catch(() => {});
    }, 3000);
    return () => window.clearInterval(timer);
  }, [documents, refreshAllData]);

  const handleRagSearch = async () => {
    if (!ragQuery.trim()) return;
    setRagBusy(true);
    setUploadError(null);
    try {
      const res = await searchRag({ query: ragQuery.trim(), mode: "hybrid", top_k: 5 });
      setRagResult(res);
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : "RAG search failed.");
    } finally {
      setRagBusy(false);
    }
  };

  const handleReindex = async (docId: string) => {
    setReindexBusy(true);
    setUploadError(null);
    try {
      const res = await reindexDocument(docId);
      setIngestNotice(
        `Re-indexed "${res.title}" (v${res.version}, ${res.chunk_count} chunk${res.chunk_count === 1 ? "" : "s"}).`
      );
      await refreshAllData();
      void fetchRagStatus().then(setRagStatus).catch(() => {});
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : "Re-index failed.");
    } finally {
      setReindexBusy(false);
    }
  };

  const filteredDocs = documents.filter((doc) => {
    const matchesCategory =
      selectedCategory === "All" || doc.category === selectedCategory;
    const q = search.toLowerCase();
    const matchesSearch =
      !q ||
      doc.title.toLowerCase().includes(q) ||
      doc.file_name.toLowerCase().includes(q) ||
      doc.tags.some((tag) => tag.toLowerCase().includes(q));
    return matchesCategory && matchesSearch;
  });

  const handleFiles = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploading(true);
    setUploadError(null);
    setIngestNotice(null);
    try {
      for (const file of Array.from(files)) {
        const cleanTitle =
          file.name.replace(/\.[^/.]+$/, "").replace(/[-_]+/g, " ") || file.name;
        const lower = file.name.toLowerCase();
        const isSupportedUpload =
          lower.endsWith(".txt") ||
          lower.endsWith(".md") ||
          lower.endsWith(".markdown") ||
          lower.endsWith(".csv") ||
          lower.endsWith(".json") ||
          lower.endsWith(".docx") ||
          lower.endsWith(".pdf");
        if (isSupportedUpload) {
          const res = await uploadDocumentFile({
            file,
            title: cleanTitle,
            category: uploadCategory,
            collection_name: collectionName.trim() || "General",
            tags: [uploadCategory.toLowerCase(), "rag"],
          });
          setIngestNotice(
            res.duplicate_detected
              ? `Duplicate detected for "${res.file_name}" (already indexed as v${res.version}, ${res.chunk_count} chunks).`
              : res.indexing_status === "processing"
                ? `Uploaded "${res.title}" — indexing large document in the background. Status will update automatically.`
                : `Indexed "${res.title}" (v${res.version}, ${res.chunk_count} chunks, ${res.embedded_chunk_count} embedded via ${res.vector_backend}).`
          );
          await refreshAllData();
        } else {
          await createDocumentMeta({
            title: cleanTitle,
            file_name: file.name,
            category: uploadCategory,
            mime_type: file.type || "application/octet-stream",
            size_bytes: file.size,
            indexed_chunks: Math.max(1, Math.round(file.size / 2048)),
            summary:
              "Metadata persisted in PostgreSQL. Upload PDF/DOCX/TXT/MD/CSV/JSON for full chunk indexing.",
            tags: [uploadCategory.toLowerCase(), "persisted"],
          });
        }
      }
      void fetchRagStatus().then(setRagStatus).catch(() => {});
    } catch (err: unknown) {
      setUploadError(
        err instanceof Error ? err.message : "Failed to ingest document."
      );
    } finally {
      setUploading(false);
    }
  };

  const onFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    void handleFiles(event.target.files);
    event.target.value = "";
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    void handleFiles(event.dataTransfer.files);
  };

  if (dataLoading) {
    return <LoadingState message="Loading Knowledge Hub metadata from PostgreSQL..." />;
  }

  return (
    <div className="space-y-6">
      {uploadError && (
        <ErrorState title="Document Upload Error" message={uploadError} />
      )}
      {ingestNotice && (
        <div className="rounded-xl border border-cyan-500/35 bg-cyan-950/25 px-4 py-2.5 text-xs text-cyan-200">
          {ingestNotice}
        </div>
      )}

      {/* Phase 8 RAG Engine Status & Hybrid Retrieval */}
      <PanelCard
        glass
        title="Hybrid RAG Retrieval (Phase 8)"
        subtitle={
          ragStatus
            ? `Backend: ${ragStatus.vector_backend} · Embeddings: ${ragStatus.embedding_configured ? ragStatus.embedding_model : "not configured (keyword fallback)"}`
            : "Checking PostgreSQL pgvector and embedding provider status..."
        }
        action={
          ragStatus && (
            <StatusBadge
              variant={ragStatus.pgvector_installed ? "healthy" : "warn"}
              label={
                ragStatus.pgvector_installed
                  ? "PGVECTOR ACTIVE"
                  : "JSONB FALLBACK"
              }
            />
          )
        }
      >
        <div className="space-y-3">
          {ragStatus && !ragStatus.pgvector_installed && (
            <p className="text-[11px] text-slate-400">
              {ragStatus.pgvector_note}
            </p>
          )}
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              id="rag-search-query"
              type="text"
              value={ragQuery}
              onChange={(e) => setRagQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void handleRagSearch();
              }}
              placeholder="Search indexed knowledge chunks with source citations..."
              className="flex-1 rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60"
            />
            <button
              type="button"
              disabled={ragBusy || !ragQuery.trim()}
              onClick={() => void handleRagSearch()}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-blue-500/40 bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {ragBusy ? "Searching..." : "Retrieve Sources"}
            </button>
          </div>
          {ragResult && (
            <div className="space-y-2 pt-1">
              <div className="flex flex-wrap items-center gap-3 font-mono text-[10px] text-slate-400">
                <span>Mode used: {ragResult.search_mode_used}</span>
                <span>Scanned: {ragResult.total_chunks_scanned} chunks</span>
                <span>Latency: {ragResult.latency_ms}ms</span>
                {ragResult.signals.uncertainty_flag && (
                  <span className="text-amber-300">Low confidence</span>
                )}
              </div>
              {ragResult.results.length === 0 ? (
                <p className="text-xs text-slate-400">
                  No matching chunks found. Ingest a TXT/MD/CSV/JSON document below first.
                </p>
              ) : (
                <div className="space-y-2">
                  {ragResult.results.map((cit) => (
                    <div
                      key={cit.chunk_id}
                      className="rounded-lg border border-slate-800 bg-obsidian-950/80 p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-cyan-300">
                          {cit.document_title}{" "}
                          <span className="font-mono text-[10px] text-slate-500">
                            · chunk #{cit.chunk_index} ({cit.file_name})
                          </span>
                        </span>
                        <span className="font-mono text-[10px] text-emerald-300">
                          score {cit.score.toFixed(3)} (kw {cit.keyword_score.toFixed(2)}
                          {cit.semantic_score !== null
                            ? ` · sem ${cit.semantic_score.toFixed(2)}`
                            : ""}
                          )
                        </span>
                      </div>
                      <p className="mt-1.5 line-clamp-3 text-[11px] leading-relaxed text-slate-300">
                        {cit.snippet}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </PanelCard>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="space-y-6 xl:col-span-4">
          <PanelCard
            title="Document Categories"
            subtitle="Filter persisted documents by classification"
          >
            <div className="space-y-1.5">
              {CATEGORIES.map((category) => {
                const count =
                  category === "All"
                    ? documents.length
                    : documents.filter((d) => d.category === category).length;
                const active = selectedCategory === category;
                return (
                  <button
                    key={category}
                    type="button"
                    onClick={() => setSelectedCategory(category)}
                    className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-xs font-medium transition ${
                      active
                        ? "border-blue-500/45 bg-blue-500/15 text-cyan-200"
                        : "border-transparent bg-obsidian-950/60 text-slate-300 hover:border-slate-800 hover:text-white"
                    }`}
                  >
                    <span className="flex items-center gap-2">
                      <FolderKanban className="h-3.5 w-3.5 text-slate-400" />
                      {category}
                    </span>
                    <span className="font-mono text-[11px] text-slate-400">
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>
          </PanelCard>

          <PanelCard
            glass
            title="Register Document Metadata"
            subtitle="Persist file metadata records to PostgreSQL"
          >
            <div className="space-y-3.5">
              <div>
                <label
                  htmlFor="upload-category"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Target Category
                </label>
                <select
                  id="upload-category"
                  name="upload_category"
                  value={uploadCategory}
                  onChange={(e) =>
                    setUploadCategory(e.target.value as KnowledgeCategory)
                  }
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-white outline-none focus:border-blue-500/60"
                >
                  {CATEGORIES.filter((c) => c !== "All").map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="upload-collection"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Collection Name
                </label>
                <input
                  id="upload-collection"
                  type="text"
                  value={collectionName}
                  onChange={(e) => setCollectionName(e.target.value)}
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-white outline-none focus:border-blue-500/60"
                />
              </div>

              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={onDrop}
                onClick={() => fileInputRef.current?.click()}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    fileInputRef.current?.click();
                  }
                }}
                className={`cursor-pointer rounded-xl border border-dashed p-6 text-center transition ${
                  isDragging
                    ? "border-cyan-400 bg-cyan-500/10"
                    : "border-slate-700 bg-obsidian-950/60 hover:border-blue-500/50"
                }`}
              >
                <Upload
                  className="mx-auto h-6 w-6 text-blue-400"
                  aria-hidden="true"
                />
                <p className="mt-2 text-xs font-medium text-slate-200">
                  {uploading
                    ? "Persisting metadata..."
                    : "Drop files here or click to browse"}
                </p>
                <p className="mt-1 font-mono text-[10px] text-slate-400">
                  PDF, DOCX, TXT, MD, CSV, JSON (max 100 MB · streaming · SHA-256 deduplicated)
                </p>
                <input
                  id="knowledge-file-upload"
                  name="knowledge_file_upload"
                  ref={fileInputRef}
                  type="file"
                  multiple
                  onChange={onFileChange}
                  className="hidden"
                />
              </div>
            </div>
          </PanelCard>
        </div>

        <PanelCard
          className="xl:col-span-8"
          title="Document Library"
          subtitle={`${filteredDocs.length} document${
            filteredDocs.length === 1 ? "" : "s"
          } persisted in PostgreSQL`}
          action={
            <div className="relative w-full sm:w-64">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
                aria-hidden="true"
              />
              <input
                id="document-search"
                name="document_search"
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search title, filename, tags..."
                aria-label="Search documents"
                className="w-full rounded-lg border border-slate-800 bg-obsidian-950 py-1.5 pl-8 pr-3 text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60"
              />
            </div>
          }
        >
          {filteredDocs.length === 0 ? (
            <EmptyState
              title="No Documents Found"
              description="Upload a file on the left to persist document metadata in PostgreSQL, or adjust your search filter."
            />
          ) : (
            <div className="space-y-3">
              {filteredDocs.map((doc) => (
                <div
                  key={doc.id}
                  className="flex flex-col justify-between gap-3 rounded-xl border border-slate-800/80 bg-obsidian-950/70 p-4 transition hover:border-slate-700 sm:flex-row sm:items-center"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <FileText
                        className="h-4 w-4 shrink-0 text-cyan-400"
                        aria-hidden="true"
                      />
                      <button
                        type="button"
                        onClick={() => setInspectedDoc(doc)}
                        className="truncate text-left text-sm font-semibold text-white hover:text-cyan-300"
                      >
                        {doc.title}
                      </button>
                      <StatusBadge variant="info" label={doc.category} />
                    </div>
                    <p className="line-clamp-2 text-xs text-slate-400">
                      {doc.summary}
                    </p>
                    <div className="flex flex-wrap items-center gap-3 pt-1 font-mono text-[11px] text-slate-500">
                      <span>{doc.file_name}</span>
                      <span>{formatFileSize(doc.size_bytes)}</span>
                      <span>
                        {doc.indexed_chunks} chunk{doc.indexed_chunks === 1 ? "" : "s"} (est.)
                      </span>
                      <span>{doc.updated_at.slice(0, 10)}</span>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setInspectedDoc(doc)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-900 px-2.5 py-1.5 text-xs text-slate-200 hover:border-blue-500/40 hover:text-cyan-300"
                    >
                      <BookOpen className="h-3.5 w-3.5" />
                      Inspect
                    </button>
                    <button
                      type="button"
                      onClick={() => void removeDocument(doc.id)}
                      aria-label={`Remove ${doc.title}`}
                      className="rounded-lg border border-slate-800 bg-obsidian-900 p-1.5 text-slate-400 transition hover:border-rose-500/40 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </PanelCard>
      </div>

      <ModalDrawer
        open={Boolean(inspectedDoc)}
        onClose={() => setInspectedDoc(null)}
        title={inspectedDoc?.title ?? "Document"}
        subtitle={
          inspectedDoc
            ? `${inspectedDoc.id} · ${inspectedDoc.file_name}`
            : undefined
        }
      >
        {inspectedDoc && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge variant="info" label={inspectedDoc.category} />
              <StatusBadge
                variant="standby"
                label={formatFileSize(inspectedDoc.size_bytes)}
              />
              <StatusBadge
                variant="queued"
                label={`${inspectedDoc.indexed_chunks} Chunk${inspectedDoc.indexed_chunks === 1 ? "" : "s"}`}
              />
              <button
                type="button"
                disabled={reindexBusy}
                onClick={() => void handleReindex(inspectedDoc.id)}
                className="inline-flex items-center gap-1 rounded-lg border border-blue-500/40 bg-blue-600/20 px-2.5 py-1 text-[11px] font-medium text-cyan-200 hover:bg-blue-600/30 disabled:opacity-50"
              >
                <RefreshCw className="h-3 w-3" />
                {reindexBusy ? "Re-indexing..." : "Re-index"}
              </button>
            </div>

            <div className="rounded-lg border border-slate-800 bg-obsidian-950/80 p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
                Summary
              </p>
              <p className="mt-1.5 leading-relaxed text-slate-200">
                {inspectedDoc.summary}
              </p>
            </div>

            <div>
              <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-slate-400">
                Tags
              </p>
              <div className="flex flex-wrap gap-1.5">
                {inspectedDoc.tags.map((tag) => (
                  <span
                    key={tag}
                    className="rounded-md border border-slate-800 bg-obsidian-950 px-2.5 py-1 font-mono text-[11px] text-cyan-300"
                  >
                    #{tag}
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}
      </ModalDrawer>
    </div>
  );
}
