import type { Locale } from "@/lib/i18n/dictionaries";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_email_verified: boolean;
  locale: string;
}

export interface Company {
  id: string;
  name: string;
  company_type: string;
  ice: string | null;
  city: string | null;
  region: string | null;
}

export interface AuthResponse {
  user: User;
  company: Company | null;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}/api/v1${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...options.headers },
    ...options,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      /* keep default */
    }
    throw new ApiError(detail, res.status);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number
  ) {
    super(message);
  }
}

export interface CompanyProfile {
  id: string;
  presentation: string | null;
  sectors: string[];
  products_services: string[];
  geographic_zones: string[];
  tender_types: string[];
  amount_min: number | null;
  amount_max: number | null;
  staff_count: number | null;
  declared_revenue: number | null;
  means_description: string | null;
}

export interface CompanyFull {
  company: {
    id: string;
    name: string;
    legal_form: string | null;
    company_type: string;
    ice: string | null;
    tax_id: string | null;
    rc: string | null;
    address: string | null;
    city: string | null;
    region: string | null;
    phone: string | null;
    website: string | null;
    logo_url: string | null;
  };
  profile: CompanyProfile | null;
  profile_completeness: number;
  activities: { id: string; label: string; sector: string | null }[];
  references: {
    id: string;
    title: string;
    client_name: string | null;
    year: number | null;
    amount: number | null;
  }[];
  certifications: {
    id: string;
    name: string;
    issuer: string | null;
    expires_at: string | null;
  }[];
}

export interface Member {
  id: string;
  user_id: string;
  role: string;
  is_active: boolean;
  joined_at: string;
  user_email: string | null;
  user_name: string | null;
}

export interface Invitation {
  id: string;
  email: string;
  role: string;
  status: string;
  expires_at: string;
}

export interface Tender {
  id: string;
  reference: string | null;
  object: string;
  buyer_name: string | null;
  procedure_type: string | null;
  nature: string | null;
  execution_location: string | null;
  region: string | null;
  city: string | null;
  publication_date: string | null;
  deadline: string | null;
  estimated_amount: number | null;
  provisional_guarantee: number | null;
  final_guarantee_pct: number | null;
  retention_pct: number | null;
  execution_duration_days: number | null;
  status: string;
  source_url: string | null;
  documents_meta: string[];
  is_demo: boolean;
  first_seen_at: string;
  is_favorite: boolean;
}

export interface TenderDetail extends Tender {
  history: { changed_at: string; changes: Record<string, { before: unknown; after: unknown }> }[];
}

export interface MatchCriterion {
  name: string;
  score: number;
  weight: number;
  detail: string;
  status: string;
}

export interface MatchResult {
  tender_id: string;
  global_score: number;
  criteria: MatchCriterion[];
  missing_info: string[];
  disclaimer: string;
}

export interface MatchedTender {
  tender: Tender;
  match: MatchResult;
}

export interface Opportunity {
  id: string;
  tender_id: string;
  status: string;
  notes: string | null;
  amount: number | null;
  created_by_id: string;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
  tender: Tender;
}

export interface OpportunityList {
  items: Opportunity[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface SavedSearch {
  id: string;
  name: string;
  filters: Record<string, unknown>;
  is_alert_enabled: boolean;
  created_at: string;
}

export interface AppNotification {
  id: string;
  type: string;
  title: string;
  body: string | null;
  link: string | null;
  tender_id: string | null;
  read_at: string | null;
  created_at: string;
}

export interface AnalysisRequirement {
  id: string;
  category: string;
  label: string;
  value: string | null;
  page: number | null;
  excerpt: string | null;
  confidence: number | null;
  is_interpretation: boolean;
}

export interface Analysis {
  id: string;
  tender_id: string | null;
  original_filename: string;
  status: string;
  provider: string | null;
  ocr_used: boolean;
  language_detected: string | null;
  error: string | null;
  created_at: string;
  result?: Record<string, unknown> | null;
  requirements?: AnalysisRequirement[];
  file_size?: number;
}

export interface TenderList {
  items: Tender[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface DashboardSummary {
  profile_completeness: number;
  members_count: number;
  profile: {
    activities_count: number;
    references_count: number;
    certifications_count: number;
  };
  tenders: { total: number; new: number; matched: number; deadlines_soon: number };
  opportunities: { total: number; by_status: Record<string, number> };
}

export const api = {
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    company_name: string;
    company_type: "company" | "individual";
    locale: Locale;
  }) => request<AuthResponse>("/auth/register", { method: "POST", body: JSON.stringify(payload) }),

  login: (email: string, password: string) =>
    request<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  logout: () => request<{ detail: string }>("/auth/logout", { method: "POST" }),

  me: () => request<AuthResponse>("/auth/me"),

  forgotPassword: (email: string) =>
    request<{ detail: string }>("/auth/password-reset/request", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  resetPassword: (token: string, newPassword: string) =>
    request<{ detail: string }>("/auth/password-reset/confirm", {
      method: "POST",
      body: JSON.stringify({ token, new_password: newPassword }),
    }),

  getCompany: () => request<CompanyFull>("/companies/me"),

  updateCompanyGeneral: (payload: Record<string, unknown>) =>
    request<{ id: string }>("/companies/me/general", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  updateProfile: (payload: Record<string, unknown>) =>
    request<CompanyProfile>("/companies/me/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  addActivity: (label: string, sector?: string) =>
    request<{ id: string }>("/companies/me/activities", {
      method: "POST",
      body: JSON.stringify({ label, sector }),
    }),
  deleteActivity: (id: string) =>
    request<void>(`/companies/me/activities/${id}`, { method: "DELETE" }),

  addReference: (payload: Record<string, unknown>) =>
    request<{ id: string }>("/companies/me/references", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteReference: (id: string) =>
    request<void>(`/companies/me/references/${id}`, { method: "DELETE" }),

  addCertification: (payload: Record<string, unknown>) =>
    request<{ id: string }>("/companies/me/certifications", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteCertification: (id: string) =>
    request<void>(`/companies/me/certifications/${id}`, { method: "DELETE" }),

  listMembers: () => request<Member[]>("/companies/me/members"),
  updateMemberRole: (id: string, role: string) =>
    request<Member>(`/companies/me/members/${id}/role?role=${role}`, { method: "PATCH" }),
  removeMember: (id: string) =>
    request<void>(`/companies/me/members/${id}`, { method: "DELETE" }),

  listInvitations: () => request<Invitation[]>("/companies/me/invitations"),
  inviteMember: (email: string, role: string) =>
    request<{ invitation: Invitation; accept_url: string | null }>(
      "/companies/me/invitations",
      { method: "POST", body: JSON.stringify({ email, role }) }
    ),
  revokeInvitation: (id: string) =>
    request<void>(`/companies/me/invitations/${id}`, { method: "DELETE" }),
  acceptInvitation: (token: string) =>
    request<{ id: string }>("/companies/invitations/accept", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),
  invitationPreview: (token: string) =>
    request<{ company_name: string; role: string; email_masked: string }>(
      `/companies/invitations/preview/${token}`
    ),

  dashboardSummary: () => request<DashboardSummary>("/dashboard/summary"),

  searchTenders: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== null) qs.set(k, String(v));
    });
    return request<TenderList>(`/tenders?${qs.toString()}`);
  },

  getTender: (id: string) => request<TenderDetail>(`/tenders/${id}`),

  tenderMatch: (id: string) => request<MatchResult>(`/tenders/${id}/match`),

  topMatches: (limit = 10) => request<MatchedTender[]>(`/matching/top?limit=${limit}`),

  semanticSearch: (q: string, limit = 20) =>
    request<{ tender_id: string; score: number; reference: string | null; object: string; buyer_name: string | null; region: string | null; deadline: string | null }[]>(
      `/ai/semantic-search`,
      { method: "POST", body: JSON.stringify({ q, limit }) }
    ),

  uploadAnalysis: (file: File, tenderId?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (tenderId) form.append("tender_id", tenderId);
    return fetch(`${API_BASE}/api/v1/analyses`, {
      method: "POST",
      credentials: "include",
      body: form,
    }).then(async (res) => {
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new ApiError(body.detail ?? `HTTP ${res.status}`, res.status);
      }
      return res.json() as Promise<Analysis>;
    });
  },

  getAnalysis: (id: string) => request<Analysis>(`/analyses/${id}`),

  listOpportunities: (params: { status?: string; page?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.page) qs.set("page", String(params.page));
    return request<OpportunityList>(`/opportunities?${qs.toString()}`);
  },

  createOpportunity: (tenderId: string, notes?: string, amount?: number) =>
    request<Opportunity>("/opportunities", {
      method: "POST",
      body: JSON.stringify({ tender_id: tenderId, notes, amount }),
    }),

  updateOpportunity: (id: string, payload: { status?: string; notes?: string; amount?: number }) =>
    request<Opportunity>(`/opportunities/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteOpportunity: (id: string) =>
    request<void>(`/opportunities/${id}`, { method: "DELETE" }),

  listNotifications: (unreadOnly = false) =>
    request<AppNotification[]>(`/notifications${unreadOnly ? "?unread_only=true" : ""}`),

  unreadCount: () => request<{ unread: number }>("/notifications/unread-count"),

  markNotificationRead: (id: string) =>
    request<void>(`/notifications/${id}/read`, { method: "POST" }),

  markAllNotificationsRead: () =>
    request<void>("/notifications/read-all", { method: "POST" }),

  listSavedSearches: () => request<SavedSearch[]>("/saved-searches"),

  createSavedSearch: (name: string, filters: Record<string, unknown>, isAlertEnabled = false) =>
    request<SavedSearch>("/saved-searches", {
      method: "POST",
      body: JSON.stringify({ name, filters, is_alert_enabled: isAlertEnabled }),
    }),

  updateSavedSearch: (id: string, payload: { name?: string; filters?: Record<string, unknown>; is_alert_enabled?: boolean }) =>
    request<SavedSearch>(`/saved-searches/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteSavedSearch: (id: string) =>
    request<void>(`/saved-searches/${id}`, { method: "DELETE" }),

  toggleFavorite: (id: string, favorite: boolean) =>
    request<{ detail?: string } | undefined>(`/tenders/${id}/favorite`, {
      method: favorite ? "POST" : "DELETE",
    }),

  importTendersCsv: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return fetch(`${API_BASE}/api/v1/tenders/import-file`, {
      method: "POST",
      credentials: "include",
      body: form,
    }).then(async (res) => {
      if (!res.ok) throw new ApiError((await res.json().catch(() => ({}))).detail ?? `HTTP ${res.status}`, res.status);
      return res.json() as Promise<{ created: number; duplicates: number; updated: number; errors: number }>;
    });
  },
};
