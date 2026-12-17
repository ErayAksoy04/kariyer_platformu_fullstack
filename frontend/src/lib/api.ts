const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN_KEY = "kariyer_ai_jwt_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token);
    else window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore
  }
}

function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const token = getStoredToken();
  return token ? { ...extra, Authorization: `Bearer ${token}` } : extra;
}

export interface BadgeItem {
  code?: string;
  name: string;
  desc: string;
}

export interface UserPublic {
  id: string;
  full_name: string;
  email: string;
  role: "student" | "company" | "university" | string;
  university?: string | null;
  department?: string | null;
  plan_tier: string;
  xp: number;
  avg_score: number;
  solved_count: number;
  academy_approved: boolean;
  badges: BadgeItem[];
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: UserPublic;
}

export interface QuotaStatus {
  user_id: string;
  plan_tier: string;
  used_submissions: number;
  submission_limit?: number | null;
  remaining_submissions?: number | null;
  unlimited: boolean;
  pro_price_tl: number;
}

export interface RubricCriterion {
  id: string;
  name: string;
  weight_pct: number;
  description: string;
  keywords: string[];
}

export interface HintItem {
  level: number;
  title: string;
  xp_cost: number;
  text: string;
}

export interface CaseItem {
  id: string;
  title: string;
  category: string;
  difficulty: string;
  xp_reward: number;
  is_sponsored: boolean;
  sponsor_company?: string | null;
  is_competition: boolean;
  summary: string;
  description: string;
  goals: string[];
  rubric: RubricCriterion[];
  hints: HintItem[];
}

export interface EvaluationResult {
  task_id: string;
  case_id: string;
  user_id: string;
  status: string;
  model: string;
  rag_backend: string;
  rag_similarity: number;
  overall_score: number;
  tier: string;
  criteria_scores: {
    criterion_id: string;
    name: string;
    weight_pct: number;
    score: number;
    matched_concepts: string[];
    missing_concepts: string[];
  }[];
  strengths: string[];
  gaps: string[];
  next_step_advice: string;
  xp_awarded: number;
  new_badges: string[];
  leaderboard_rank: number;
  latency_ms: number;
}

export interface LeaderboardEntry {
  rank: number;
  user_id: string;
  full_name: string;
  university: string;
  avg_score: number;
  xp: number;
}

export interface PortfolioData {
  user_id: string;
  full_name: string;
  university?: string | null;
  department?: string | null;
  plan_tier?: string;
  xp: number;
  avg_score: number;
  academy_approved: boolean;
  badges: BadgeItem[];
  submissions: EvaluationResult[];
}

export interface CandidateItem {
  user_id: string;
  full_name: string;
  university?: string | null;
  department?: string | null;
  avg_score: number;
  xp: number;
  academy_approved: boolean;
}

export interface UniversityAnalytics {
  pilot_university_lift_pct: number;
  approved_count: number;
  students: {
    user_id: string;
    full_name: string;
    university?: string | null;
    department?: string | null;
    solved: number;
    avg_score: number;
    academy_approved: boolean;
  }[];
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function parseError(res: Response, fallback: string): Promise<string> {
  try {
    const data = await res.json();
    return data.detail || fallback;
  } catch {
    return fallback;
  }
}

export async function registerUser(payload: {
  full_name: string;
  email: string;
  password: string;
  role: string;
  university?: string;
  department?: string;
}): Promise<AuthResponse> {
  const res = await fetch(`${API_BASE}/api/v1/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(await parseError(res, "Kayıt başarısız"), res.status);
  const data: AuthResponse = await res.json();
  setStoredToken(data.access_token);
  return data;
}

export async function loginUser(email: string, password: string): Promise<AuthResponse> {
  const res = await fetch(`${API_BASE}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new ApiError(await parseError(res, "Giriş başarısız"), res.status);
  const data: AuthResponse = await res.json();
  setStoredToken(data.access_token);
  return data;
}

export async function fetchMe(): Promise<UserPublic> {
  const res = await fetch(`${API_BASE}/api/v1/auth/me`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new ApiError("Oturum geçersiz", res.status);
  return res.json();
}

export async function fetchQuota(userId?: string): Promise<QuotaStatus> {
  const qs = userId ? `?user_id=${encodeURIComponent(userId)}` : "";
  const res = await fetch(`${API_BASE}/api/v1/billing/quota${qs}`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new ApiError("Kota bilgisi alınamadı", res.status);
  return res.json();
}

export async function upgradeToPro(userId?: string): Promise<QuotaStatus> {
  const qs = userId ? `?user_id=${encodeURIComponent(userId)}` : "";
  const res = await fetch(`${API_BASE}/api/v1/billing/upgrade${qs}`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!res.ok) throw new ApiError(await parseError(res, "Pro yükseltme başarısız"), res.status);
  return res.json();
}

export async function fetchCases(): Promise<CaseItem[]> {
  const res = await fetch(`${API_BASE}/api/v1/cases`, { cache: "no-store" });
  if (!res.ok) throw new ApiError("Vakalar alınamadı", res.status);
  return res.json();
}

export async function submitAnswerAsync(payload: {
  user_id: string;
  case_id: string;
  answer_text: string;
  hints_used: number;
}): Promise<{ task_id: string; status: string; poll_url: string }> {
  const res = await fetch(`${API_BASE}/api/v1/submissions`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(await parseError(res, "Gönderim kuyruğa alınamadı"), res.status);
  return res.json();
}

export async function pollSubmissionResult(taskId: string, maxAttempts = 80): Promise<EvaluationResult> {
  for (let i = 0; i < maxAttempts; i++) {
    const res = await fetch(`${API_BASE}/api/v1/submissions/${taskId}`, { cache: "no-store" });
    if (res.ok) {
      const data = await res.json();
      if (data.status === "completed") return data as EvaluationResult;
      if (data.status === "failed") throw new Error(data.error || "Değerlendirme başarısız");
    }
    await new Promise((r) => setTimeout(r, 450));
  }
  throw new Error("Değerlendirme zaman aşımına uğradı");
}

export async function fetchLeaderboard(university?: string): Promise<LeaderboardEntry[]> {
  const qs = university && university !== "all" ? `?university=${encodeURIComponent(university)}` : "";
  const res = await fetch(`${API_BASE}/api/v1/leaderboard${qs}`, { cache: "no-store" });
  if (!res.ok) throw new ApiError("Liderlik tablosu alınamadı", res.status);
  return res.json();
}

export async function fetchPortfolio(userId: string): Promise<PortfolioData> {
  const res = await fetch(`${API_BASE}/api/v1/portfolio/${userId}`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new ApiError("Portföy alınamadı", res.status);
  return res.json();
}

export async function createCompanyCase(payload: {
  title: string;
  sponsor_company: string;
  category: string;
  difficulty: string;
  description: string;
}): Promise<CaseItem> {
  const res = await fetch(`${API_BASE}/api/v1/company/cases`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(await parseError(res, "Şirket vakası oluşturulamadı"), res.status);
  return res.json();
}

export async function fetchCandidates(minScore = 4.0): Promise<CandidateItem[]> {
  const res = await fetch(`${API_BASE}/api/v1/company/candidates?min_score=${minScore}`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new ApiError("Aday listesi alınamadı", res.status);
  return res.json();
}

export async function sendInterviewInvite(payload: {
  company_name: string;
  candidate_user_id: string;
  case_id: string;
}) {
  const res = await fetch(`${API_BASE}/api/v1/company/invites`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(await parseError(res, "Mülakat daveti gönderilemedi"), res.status);
  return res.json();
}

export async function fetchUniversityAnalytics(): Promise<UniversityAnalytics> {
  const res = await fetch(`${API_BASE}/api/v1/university/analytics`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new ApiError("Üniversite analitikleri alınamadı", res.status);
  return res.json();
}

export async function approveStudentPortfolio(userId: string, approved: boolean): Promise<UserPublic> {
  const res = await fetch(`${API_BASE}/api/v1/university/students/${userId}/approve`, {
    method: "PATCH",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ approved }),
  });
  if (!res.ok) throw new ApiError(await parseError(res, "Akademi onayı güncellenemedi"), res.status);
  return res.json();
}
