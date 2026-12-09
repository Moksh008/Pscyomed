/**
 * Typed client for the IndoPsyche Adapt API.
 * Types mirror apps/api/schemas.py and the router response dicts.
 */

const BASE_URL: string = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '');
const TOKEN_KEY = 'indopsyche.token';

// ------------------------------------------------------------------ types
export type Role = 'ADMIN' | 'RESEARCHER' | 'CLINICIAN' | 'LINGUIST' | 'AI_RESEARCHER';
export const REVIEWER_ROLES: Role[] = ['ADMIN', 'RESEARCHER', 'CLINICIAN', 'LINGUIST'];

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  organization: string | null;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface RegisterRequest {
  email: string;
  full_name: string;
  password: string;
  organization?: string | null;
}

export interface ProjectStats {
  instruments: number;
  items: number;
  items_with_candidates: number;
  approved_items: number;
  items_needing_revision: number;
  rejected_candidates: number;
  reviews: number;
}

export type ProjectStatus = 'DRAFT' | 'ADAPTING' | 'REVIEWING' | 'PILOT_TESTING' | 'COMPLETED';

export interface Project {
  id: number;
  name: string;
  description: string | null;
  source_language: string;
  target_language: string;
  target_population: string;
  region: string;
  construct: string | null;
  status: ProjectStatus | string;
  owner_id: number;
  created_at: string;
  stats: ProjectStats | null;
}

export interface ProjectCreate {
  name: string;
  description?: string | null;
  source_language?: string;
  target_language?: string;
  target_population?: string;
  region?: string;
  construct?: string | null;
}

export type ItemStatus = 'APPROVED' | 'NEEDS_REVISION' | 'IN_REVIEW' | 'NOT_STARTED';

export interface ProjectItemSummary {
  id: number;
  item_number: number;
  original_text: string;
  construct: string | null;
  status: ItemStatus;
  candidate_count: number;
  best_reward: number | null;
}

export interface ProjectInstrument {
  id: number;
  name: string;
  construct: string | null;
  version: string;
  license: string | null;
  response_options: string[] | null;
  translated_response_options: string[] | null;
  items: ProjectItemSummary[];
}

export interface ProjectDetail {
  project: Project;
  instruments: ProjectInstrument[];
  disclaimer: string;
}

export interface Member {
  user_id: number;
  email: string;
  full_name: string;
  role: Role;
}

export interface ItemOut {
  id: number;
  item_number: number;
  original_text: string;
  construct: string | null;
  response_type: string;
  response_options: string[] | null;
}

export interface InstrumentOut {
  id: number;
  project_id: number;
  name: string;
  version: string;
  source: string | null;
  license: string | null;
  construct: string | null;
  source_language: string;
  original_filename: string | null;
  response_options: string[] | null;
  translated_response_options: string[] | null;
  created_at: string;
  items: ItemOut[];
  warnings: string[];
}

export interface InstrumentCreate {
  name: string;
  construct?: string | null;
  version?: string;
  source?: string | null;
  license?: string | null;
  raw_text?: string | null;
  items?: { item_number: number; original_text: string; construct?: string | null }[];
  response_options?: string[] | null;
}

/** AI = LLM adaptation, MT = literal machine-translation baseline, EXPERT = human-authored. */
export type CandidateOrigin = 'AI' | 'MT' | 'EXPERT';
export type CandidateStatus = 'GENERATED' | 'APPROVED' | 'REVISION_REQUESTED' | 'REJECTED' | 'SUPERSEDED';
export type Decision = 'ACCEPT' | 'REVISE' | 'REJECT';
export const REVIEW_FLAGS = ['cultural_concern', 'linguistic_concern', 'construct_drift', 'safety_concern', 'other'] as const;
export type ReviewFlag = (typeof REVIEW_FLAGS)[number];

export interface JudgeDetails {
  semantic: number;
  cultural: number;
  linguistic: number;
  psychometric: number;
  drift_risk: number;
  verdict: string;
  issues: string[];
}

export interface ScoreDetails {
  heuristic?: Record<string, number>;
  judge?: JudgeDetails | null;
  signals?: Record<string, unknown>;
  flags?: string[];
  weights?: Record<string, number>;
  [key: string]: unknown;
}

export interface Review {
  id: number;
  candidate_id: number;
  reviewer_id: number;
  reviewer_name: string | null;
  semantic_rating: number;
  cultural_rating: number;
  linguistic_rating: number;
  psychometric_rating: number;
  overall_rating: number;
  decision: Decision;
  flags: string[];
  comments: string | null;
  created_at: string;
}

export interface Candidate {
  id: number;
  item_id: number;
  run_id: number | null;
  parent_id: number | null;
  version: number;
  origin: CandidateOrigin | string;
  adapted_text: string;
  /** Back-translation produced by the generator itself. */
  back_translation: string;
  /** Back-translation from a separate MT model (used by the reward engine when present). */
  independent_back_translation?: string | null;
  cultural_rationale: string;
  risks: string[];
  evidence_ids: string[];
  confidence: number;
  critic_notes: string | null;
  score_semantic: number;
  score_cultural: number;
  score_linguistic: number;
  score_psychometric: number;
  penalty_risk: number;
  total_reward: number;
  score_details: ScoreDetails;
  rank: number | null;
  status: CandidateStatus;
  created_by: number | null;
  created_at: string;
  reviews: Review[];
}

export interface KnowledgeDoc {
  id: string;
  title: string;
  content: string;
  source: string;
  source_type: string;
  language: string;
  region: string | null;
  population: string | null;
  domain: string | null;
  year: number | null;
  keywords?: string[];
  user_contributed?: boolean;
  relevance?: number;
  score?: number;
}

export interface Run {
  id: number;
  item_id: number;
  provider: string;
  model_version: string;
  translator?: string | null;
  target_language: string;
  target_population: string;
  prompt: string;
  evidence: KnowledgeDoc[];
  reward_weights: Record<string, unknown>;
  critic_summary: string | null;
  created_at: string;
}

export interface ItemDetail extends ItemOut {
  instrument_id: number;
  candidates: Candidate[];
  runs: Run[];
}

export interface AdaptResponse {
  run: Run;
  candidates: Candidate[];
}

export interface ReviewCreate {
  semantic_rating: number;
  cultural_rating: number;
  linguistic_rating: number;
  psychometric_rating: number;
  overall_rating: number;
  decision: Decision;
  flags: ReviewFlag[];
  comments?: string | null;
}

export interface ManualCandidate {
  adapted_text: string;
  back_translation?: string;
  cultural_rationale?: string;
  parent_id?: number | null;
}

export interface CandidateEdit {
  adapted_text: string;
  back_translation?: string | null;
  cultural_rationale?: string | null;
}

export interface QuickAdaptItem {
  item_number: number;
  original_text: string;
  construct: string | null;
  adapted_text: string | null;
  back_translation?: string;
  cultural_rationale?: string;
  risks?: string[];
  scores?: Record<string, unknown>;
  evidence?: { id: string; title: string; source: string }[];
  error: string | null;
}

export interface QuickAdaptResponse {
  instrument_name: string;
  construct: string | null;
  provider: string;
  response_options: string[];
  translated_response_options: string[] | null;
  total_items: number;
  items: QuickAdaptItem[];
  warnings: string[];
}

export interface QuickAdaptRequest {
  name?: string;
  raw_text: string;
  target_language?: string;
  target_population?: string;
  construct?: string | null;
}

export interface KnowledgeDocIn {
  title: string;
  content: string;
  source: string;
  source_type: 'research_paper' | 'guideline' | 'lexicon' | 'validation_study' | 'other';
  language: string;
  region?: string | null;
  population?: string | null;
  domain?: string | null;
  year?: number | null;
  keywords: string[];
}

export interface Dataset {
  id: number;
  project_id: number;
  name: string;
  columns: string[];
  dropped_columns: string[];
  n_respondents: number;
  created_at: string;
}

export interface Reliability {
  cronbach_alpha: number | null;
  alpha_ci95: [number | null, number | null];
  mcdonald_omega: number | null;
  items_count: number;
  sample_size: number;
  excluded_incomplete_rows: number;
  interpretation: string;
}

export interface ItemAnalysis {
  item: string;
  n: number;
  mean: number | null;
  sd: number | null;
  difficulty: number | null;
  corrected_item_total_r: number | null;
  alpha_if_deleted: number | null;
  factor_loading: number | null;
  floor_pct: number | null;
  ceiling_pct: number | null;
  distribution: Record<string, number>;
  flag: string | null;
}

export interface ContentValidity {
  s_cvi_ave: number | null;
  s_cvi_ua: number | null;
  items: { item: string; experts: number; relevant: number; i_cvi: number | null; acceptable: boolean }[];
  relevant_threshold?: number;
  interpretation: string;
}

export interface Agreement {
  method: 'cohen' | 'fleiss' | null;
  kappa: number | null;
  subjects: number;
  raters_per_subject?: number;
  interpretation: string;
}

export interface Validity {
  content_validity: ContentValidity;
  decision_agreement: Agreement;
  overall_rating_agreement?: Agreement;
}

export interface EfaItem {
  item: string;
  loadings: (number | null)[];
  communality: number | null;
  primary_factor: number;
  flag: string | null;
}

export interface EfaResult {
  n: number;
  items_count: number;
  n_factors: number;
  requested_factors?: number;
  notes?: string[];
  rotation: string;
  extraction: string;
  kmo: { overall: number | null; per_item: Record<string, number | null>; interpretation: string };
  bartlett: { chi_square: number | null; df: number | null; p_value: number | null; note?: string };
  parallel_analysis: {
    observed_eigenvalues: (number | null)[];
    random_eigenvalues: (number | null)[];
    suggested_factors: number;
    kaiser_factors: number;
  };
  items: EfaItem[];
  variance_explained: (number | null)[];
  total_variance_explained: number | null;
  factor_correlations: (number | null)[][] | null;
}

export type EfaOutcome = EfaResult | { error: string };
export type Rotation = 'promax' | 'varimax' | 'none';

export interface AnalysisResults {
  reliability: Reliability;
  items: ItemAnalysis[];
  total_score: Record<string, number | null>;
  notes?: string[];
  dataset?: { id: number; name: string; synthetic: boolean };
  validity?: Validity;
  efa?: EfaOutcome;
}

export interface Report {
  id: number;
  dataset_id: number;
  results: AnalysisResults;
  created_at: string;
}

export interface ProjectPsychometrics {
  datasets: Dataset[];
  latest_report: Report | null;
  validity: Validity;
}

export interface AuditEntry {
  id: number;
  user_id: number | null;
  project_id: number | null;
  entity_type: string;
  entity_id: number | null;
  action: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface SpearmanResult {
  rho: number;
  p_value: number;
  n: number;
}

export interface ModelSummary {
  model_version: string;
  candidates: number;
  reviewed: number;
  mean_semantic: number;
  mean_cultural: number;
  mean_linguistic: number;
  mean_psychometric: number;
  mean_overall: number;
  mean_risk: number;
  mean_human_overall: number | null;
  acceptance_rate: number | null;
  evidence_grounding_rate: number;
}

export interface ExperimentsSummary {
  models: ModelSummary[];
  calibration: Record<string, SpearmanResult | null>;
  total_candidates: number;
  total_reviews: number;
}

export interface Health {
  status: string;
  service: string;
  version: string;
  database: string;
  llm_provider: string;
  translator?: string | null;
  embeddings?: string | null;
  ollama?: { url: string; model: string; reachable: boolean; model_available?: boolean; error?: string };
  kb_documents: number;
  registration_open: boolean;
}

export type JobStatus = 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';
export const ACTIVE_JOB_STATUSES: JobStatus[] = ['QUEUED', 'RUNNING'];

export interface Job {
  id: number;
  project_id: number;
  instrument_id: number;
  status: JobStatus | string;
  total: number;
  done: number;
  failed: number;
  skipped: number;
  errors: { item_id: number; item_number: number; error: string }[] | null;
  progress: number;
  params?: { force?: boolean; num_candidates?: number | null } | null;
  created_by?: number | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface UserUpdate {
  role?: Role;
  is_active?: boolean;
}

// ------------------------------------------------------------------ token storage
export const tokenStore = {
  get: (): string | null => {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

// ------------------------------------------------------------------ errors
export class ApiError extends Error {
  status: number;
  code?: string;
  body: unknown;
  constructor(message: string, status: number, code?: string, body?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.body = body;
  }
}

interface ValidationIssue {
  loc?: (string | number)[];
  msg?: string;
}

function formatDetail(detail: unknown): string | null {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const parts = (detail as ValidationIssue[]).map((d) => {
      const loc = (d.loc ?? []).filter((p) => p !== 'body' && p !== 'query' && p !== 'path').join('.');
      const msg = (d.msg ?? 'Invalid value').replace(/^Value error, /, '');
      return loc ? `${loc}: ${msg}` : msg;
    });
    return parts.join('; ');
  }
  if (detail && typeof detail === 'object') return JSON.stringify(detail);
  return null;
}

export function errorMessage(e: unknown): string {
  if (e instanceof Error) return e.message;
  return String(e);
}

const AUTH_PATHS = ['/api/auth/login', '/api/auth/register'];

function handleUnauthorized() {
  tokenStore.clear();
  window.dispatchEvent(new Event('indopsyche:logout'));
  if (!window.location.pathname.startsWith('/login') && !window.location.pathname.startsWith('/register')) {
    const next = encodeURIComponent(window.location.pathname + window.location.search);
    window.location.assign(`/login?next=${next}`);
  }
}

type Body = Record<string, unknown> | unknown[] | FormData | undefined;

async function raw(method: string, path: string, body?: Body): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch(`${BASE_URL}${path}`, { method, headers, body: payload });
  } catch {
    throw new ApiError('Cannot reach the API server. Check your connection or that the backend is running.', 0);
  }
  if (!res.ok) {
    let data: unknown = null;
    try {
      data = await res.json();
    } catch {
      /* non-JSON error body */
    }
    const obj = (data ?? {}) as { detail?: unknown; code?: string };
    const msg = formatDetail(obj.detail) ?? `${res.status} ${res.statusText || 'Request failed'}`;
    if (res.status === 401 && !AUTH_PATHS.includes(path)) handleUnauthorized();
    throw new ApiError(msg, res.status, obj.code, data);
  }
  return res;
}

async function request<T>(method: string, path: string, body?: Body): Promise<T> {
  const res = await raw(method, path, body);
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

/** Download an authenticated endpoint as a file (bearer header can't go on a plain link). */
async function download(path: string, fallbackName: string): Promise<Response> {
  const res = await raw('GET', path);
  const blob = await res.blob();
  const cd = res.headers.get('Content-Disposition') ?? '';
  const match = /filename="?([^";]+)"?/i.exec(cd);
  saveBlob(blob, match?.[1] ?? fallbackName);
  return res;
}

export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const q = (params: Record<string, string | number | undefined | null>) => {
  const s = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') s.set(k, String(v));
  });
  const str = s.toString();
  return str ? `?${str}` : '';
};

// ------------------------------------------------------------------ endpoints
export const api = {
  health: () => request<Health>('GET', '/api/health'),

  // auth
  login: (email: string, password: string) => request<TokenResponse>('POST', '/api/auth/login', { email, password }),
  register: (body: RegisterRequest) => request<TokenResponse>('POST', '/api/auth/register', { ...body }),
  me: () => request<User>('GET', '/api/auth/me'),

  // projects
  listProjects: () => request<Project[]>('GET', '/api/projects'),
  createProject: (body: ProjectCreate) => request<Project>('POST', '/api/projects', { ...body }),
  getProject: (id: number | string) => request<ProjectDetail>('GET', `/api/projects/${id}`),
  updateProject: (id: number | string, body: Partial<Project>) =>
    request<Project>('PATCH', `/api/projects/${id}`, { ...body }),
  deleteProject: (id: number | string) => request<void>('DELETE', `/api/projects/${id}`),
  listMembers: (id: number | string) => request<Member[]>('GET', `/api/projects/${id}/members`),
  addMember: (id: number | string, email: string) =>
    request<Member>('POST', `/api/projects/${id}/members`, { email }),
  removeMember: (id: number | string, userId: number) =>
    request<void>('DELETE', `/api/projects/${id}/members/${userId}`),
  audit: (id: number | string, limit = 200) =>
    request<AuditEntry[]>('GET', `/api/projects/${id}/audit${q({ limit })}`),
  downloadReport: (id: number | string, format: 'json' | 'csv' | 'markdown'): Promise<unknown> =>
    download(`/api/projects/${id}/report${q({ format })}`, `project_${id}_report.${format === 'markdown' ? 'md' : format}`),
  downloadPreferences: (id: number | string): Promise<unknown> =>
    download(`/api/projects/${id}/preferences`, `project_${id}_preferences.jsonl`),
  /** Downloads the JSONL file and resolves to the number of records (X-Record-Count), or null if unknown. */
  downloadTrainingData: async (id: number | string, kind: 'sft' | 'dpo'): Promise<number | null> => {
    const res = await download(`/api/projects/${id}/training-data${q({ kind })}`, `project_${id}_${kind}.jsonl`);
    const n = Number(res.headers.get('X-Record-Count'));
    return res.headers.has('X-Record-Count') && Number.isFinite(n) ? n : null;
  },

  // background jobs
  adaptAll: (instrumentId: number, body: { force?: boolean; num_candidates?: number } = {}) =>
    request<Job>('POST', `/api/instruments/${instrumentId}/adapt-all`, { ...body }),
  getJob: (jobId: number) => request<Job>('GET', `/api/jobs/${jobId}`),
  cancelJob: (jobId: number) => request<Job>('POST', `/api/jobs/${jobId}/cancel`),
  projectJobs: (projectId: number | string) => request<Job[]>('GET', `/api/projects/${projectId}/jobs`),

  // users (admin)
  listUsers: () => request<User[]>('GET', '/api/users'),
  updateUser: (userId: number, body: UserUpdate) => request<User>('PATCH', `/api/users/${userId}`, { ...body }),

  // instruments
  createInstrument: (projectId: number | string, body: InstrumentCreate) =>
    request<InstrumentOut>('POST', `/api/projects/${projectId}/instruments`, { ...body }),
  uploadInstrument: (projectId: number | string, file: File, meta: { name?: string; construct?: string; license?: string }) => {
    const fd = new FormData();
    fd.append('file', file);
    if (meta.name) fd.append('name', meta.name);
    if (meta.construct) fd.append('construct', meta.construct);
    if (meta.license) fd.append('license', meta.license);
    return request<InstrumentOut>('POST', `/api/projects/${projectId}/instruments/upload`, fd);
  },
  addSampleInstrument: (projectId: number | string) =>
    request<InstrumentOut>('POST', `/api/projects/${projectId}/instruments/sample`),
  deleteInstrument: (id: number) => request<void>('DELETE', `/api/instruments/${id}`),
  translateOptions: (instrumentId: number) =>
    request<InstrumentOut>('POST', `/api/instruments/${instrumentId}/translate-options`),

  // adaptation
  getItem: (itemId: number) => request<ItemDetail>('GET', `/api/items/${itemId}`),
  adaptItem: (itemId: number, numCandidates?: number) =>
    request<AdaptResponse>('POST', `/api/items/${itemId}/adapt`, numCandidates ? { num_candidates: numCandidates } : {}),
  regenerate: (candidateId: number) => request<AdaptResponse>('POST', `/api/adaptations/${candidateId}/regenerate`, {}),
  addManualCandidate: (itemId: number, body: ManualCandidate) =>
    request<Candidate>('POST', `/api/items/${itemId}/candidates`, { ...body }),
  editCandidate: (candidateId: number, body: CandidateEdit) =>
    request<Candidate>('PUT', `/api/adaptations/${candidateId}`, { ...body }),
  history: (candidateId: number) => request<Candidate[]>('GET', `/api/adaptations/${candidateId}/history`),
  review: (candidateId: number, body: ReviewCreate) =>
    request<Candidate>('POST', `/api/adaptations/${candidateId}/review`, { ...body }),
  quickAdapt: (body: QuickAdaptRequest) => request<QuickAdaptResponse>('POST', '/api/quick-adapt', { ...body }),

  // knowledge base
  searchKnowledge: (params: { q: string; language?: string; population?: string; source_type?: string; top_k?: number }) =>
    request<KnowledgeDoc[]>('GET', `/api/knowledge/search${q(params)}`),
  listDocuments: () => request<KnowledgeDoc[]>('GET', '/api/knowledge/documents'),
  addDocument: (body: KnowledgeDocIn) => request<KnowledgeDoc>('POST', '/api/knowledge/documents', { ...body }),
  deleteDocument: (docId: string) =>
    request<void>('DELETE', `/api/knowledge/documents/${docId.replace(/^USER_/, '')}`),

  // psychometrics
  uploadDataset: (projectId: number | string, file: File, name?: string) => {
    const fd = new FormData();
    fd.append('project_id', String(projectId));
    fd.append('file', file);
    if (name) fd.append('name', name);
    return request<Dataset>('POST', '/api/psychometrics/upload', fd);
  },
  syntheticDataset: (projectId: number | string, n = 150) =>
    request<Dataset>('POST', `/api/projects/${projectId}/datasets/synthetic${q({ n })}`),
  deleteDataset: (datasetId: number) => request<void>('DELETE', `/api/psychometrics/datasets/${datasetId}`),
  analyze: (
    datasetId: number,
    scaleMin?: number | null,
    scaleMax?: number | null,
    opts: { n_factors?: number | null; rotation?: Rotation } = {},
  ) =>
    request<Report>('POST', '/api/psychometrics/analyze', {
      dataset_id: datasetId,
      scale_min: scaleMin ?? null,
      scale_max: scaleMax ?? null,
      n_factors: opts.n_factors ?? null,
      rotation: opts.rotation ?? 'promax',
    }),
  projectPsychometrics: (projectId: number | string) =>
    request<ProjectPsychometrics>('GET', `/api/projects/${projectId}/psychometrics`),

  // experiments
  experiments: () => request<ExperimentsSummary>('GET', '/api/experiments/summary'),
};
