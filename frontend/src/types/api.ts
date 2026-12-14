/** API shapes for SPECS.md sections 5 and 9. Names match the Pydantic models. */

export const NOT_STATED = "not stated";

export type SearchMode = "discover" | "targets" | "hybrid";

export type WorkModePreference = "onsite" | "hybrid" | "remote";

export type WorkMode = WorkModePreference | "not_stated";

export type SourceType = "official" | "ats" | "platform";

export type ListingStatus = "open" | "closed" | "unverified";

export type SkillTag = "matched" | "related" | "missing";

export type RoleFit = "exact" | "related" | "weak";

export type EligibilityLabel = "eligible" | "unclear" | "not_eligible";

export type StageId =
  | "profile"
  | "discovery"
  | "extraction"
  | "normalise"
  | "rank"
  | "verify"
  | "present";

export type RunState = "running" | "completed" | "cancelled";

export type ExportFormat = "csv" | "json";

export interface PlannedQuery {
  query: string;
  purpose: string | null;
  location: string | null;
  include_domains: string[];
  exclude_domains: string[];
}

export interface Profile {
  normalised_skills: string[];
  role_synonyms: string[];
  queries: PlannedQuery[];
}

export interface SearchRequest {
  profile_text: string;
  degree: string;
  grad_year: number;
  skills: string[];
  preferred_roles: string[];
  mode?: SearchMode;
  target_companies?: string[];
  locations?: string[];
  work_modes?: WorkModePreference[];
  min_duration_months?: number | null;
  min_stipend_inr?: number | null;
  domains?: string[];
  resume_text?: string | null;
}

export interface EvidenceItem {
  quote: string;
  url: string;
}

export interface SkillAssessment {
  skill: string;
  tag: SkillTag;
  profile_quote: string | null;
}

export interface ScoreBreakdown {
  required_skills: number;
  preferred_skills: number;
  role_fit: number;
  eligibility: number;
  preferences: number;
}

export interface MatchRationale {
  skills: SkillAssessment[];
  role_fit: RoleFit;
  eligibility_label: EligibilityLabel;
  reason: string;
  matched: string[];
  related: string[];
  missing: string[];
}

export interface Listing {
  id: string;
  search_mode: SearchMode;
  company: string;
  role_title: string;
  source_type: SourceType;
  source_url: string;
  location: string;
  work_mode: WorkMode;
  duration: string;
  stipend: string;
  eligibility: string;
  skills_required: string[];
  skills_preferred: string[];
  deadline: string;
  deadline_ambiguous: boolean;
  apply_url: string;
  preferred_source: string;
  all_source_urls: string[];
  retrieved_at: string;
  match_score: number | null;
  match_rationale: MatchRationale | null;
  score_breakdown: ScoreBreakdown | null;
  target_boost: 0 | 5 | null;
  status: ListingStatus;
  confidence: number | null;
  evidence: Record<string, EvidenceItem>;
}

export interface SourceFailure {
  url: string;
  stage: StageId;
  code: string;
  message: string;
  timestamp: string;
}

export interface SourceCoverage {
  official: number;
  ats: number;
  platform: number;
}

export interface RunStats {
  searches: number;
  pages_fetched: number;
  agent_runs: number;
  grok_tokens: number;
  cache_hits: number;
  elapsed_seconds: number;
  coverage_by_source_type: SourceCoverage;
}

export interface SearchAccepted {
  run_id: string;
}

export interface SearchSnapshot {
  run_id: string;
  mode: SearchMode;
  state: RunState;
  profile: Profile | null;
  listings: Listing[];
  failures: SourceFailure[];
  stats: RunStats;
}

interface SearchEventEnvelope {
  run_id: string;
  sequence: number;
  timestamp: string;
}

export interface StageStartedEvent extends SearchEventEnvelope {
  event: "stage_started";
  stage: StageId;
}

export interface SourceFoundEvent extends SearchEventEnvelope {
  event: "source_found";
  url: string;
  domain: string;
  source_type: SourceType;
  query: string;
}

export interface ListingAddedEvent extends SearchEventEnvelope {
  event: "listing_added";
  listing: Listing;
}

export interface ListingUpdatedEvent extends SearchEventEnvelope {
  event: "listing_updated";
  listing: Listing;
}

export interface SourceFailedEvent extends SearchEventEnvelope {
  event: "source_failed";
  failure: SourceFailure;
}

export interface StatsEvent extends SearchEventEnvelope {
  event: "stats";
  stats: RunStats;
}

export interface RunCompletedEvent extends SearchEventEnvelope {
  event: "run_completed";
}

export type SearchEvent =
  | StageStartedEvent
  | SourceFoundEvent
  | ListingAddedEvent
  | ListingUpdatedEvent
  | SourceFailedEvent
  | StatsEvent
  | RunCompletedEvent;

/** JSON export is the listing schema. CSV uses the same fields. */
export type ListingExport = Listing[];
