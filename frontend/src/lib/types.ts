// API contracts mirrored from backend/app/schemas (keep in sync; OpenAPI codegen is a planned step).

export type Role = "admin" | "operator" | "customer" | "readonly";

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface User {
  id: string;
  email: string | null;
  full_name: string | null;
  role: Role;
  is_active: boolean;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export type BusinessStatus =
  | "discovered" | "scored" | "profiled" | "generated" | "published" | "claimed" | "archived";

export interface Business {
  id: string;
  name: string;
  slug: string;
  industry: string | null;
  city: string | null;
  province: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;
  facebook: string | null;
  country: string;
  sole_trader: boolean | null;
  registry_id: string | null;
  registry_match: string | null;
  status: BusinessStatus;
  score: number | null;
  score_breakdown: { breakdown?: Record<string, number>; reasons?: string[] } | null;
  generate_candidate: boolean;
  created_at: string;
}

export interface DiscoveryRunProgress {
  queries_done?: number;
  queries_planned?: number;
  found?: number;
  prospects?: number;
  target?: number;
  sources?: string[];
  current?: string;
  warnings?: string[];
  register?: { checked: number; confirmed: number; closed: number; merged: number };
}

export interface DiscoveryRun {
  id: string;
  source: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  total_records: number;
  created_count: number;
  duplicate_count: number;
  error_count: number;
  errors: { row: number | null; error: string }[];
  campaign_id: string | null;
  progress: DiscoveryRunProgress;
  cancel_requested: boolean;
  started_at: string;
  finished_at: string | null;
}

export interface DiscoveryCampaign {
  id: string;
  name: string;
  description: string | null;
  cities: string[];
  categories: string[];
  sources: string[];
  enrichment_tiers: string[] | null;
  target: number;
  per_query: number;
  country: string;
  /** Of the plan prices its businesses see; null follows the default currency. */
  currency: string | null;
  created_at: string;
  updated_at: string;
  last_run: DiscoveryRun | null;
}

/** A country a campaign can target (GET /discovery/countries). */
export interface CampaignCountry {
  code: string;
  name: string;
  calling_code: string;
  timezone: string;
  european: boolean;
  needs_review: boolean;
  ai_calls: "consent" | "landline" | "review";
  line_lookup: boolean;
  has_regions: boolean;
  sources: string[];
  rules_reviewed: number;
  rules_total: number;
}

export type ContactChannel = "email" | "sms" | "human_call" | "ai_call";
export type ContactRuleKind = "allowed" | "consent_required" | "blocked";

export interface ContactRule {
  country: string;
  channel: ContactChannel;
  subject: "company" | "sole_trader";
  rule: ContactRuleKind;
  screening: string | null;
  note: string | null;
  source_url: string | null;
  suggested: boolean;
  reviewed: boolean;
  reviewed_at: string | null;
  effective: ContactRuleKind;
  locked: boolean;
}

export interface DiscoverySourceInfo {
  id: string;
  name: string;
  category: "directory" | "registry" | "test";
  discovery_source: string;
  requires_key: boolean;
  configured: boolean;
  billed: boolean;
  note: string | null;
  countries: string[] | null;
}

export interface EnrichmentTierInfo {
  id: string;
  name: string;
  billed: boolean;
  enabled: boolean;
  note: string;
}

export interface Suppression {
  id: string;
  kind: "email" | "domain" | "phone";
  value: string;
  reason: string;
  note: string | null;
  created_by: string | null;
  created_at: string;
}

export interface BusinessContact {
  id: string;
  kind: "email" | "phone" | "owner";
  value: string;
  source: string;
  source_ref: string | null;
  value_type: "observed" | "derived" | "predicted" | "user_supplied";
  verification_status: "unverified" | "verified" | "invalid";
  confidence: number;
  purpose: string;
  policy_decision: "allow" | "redacted" | "blocked";
  reason_code: string | null;
  acquired_at: string;
}

export type WebsiteStatus = "draft" | "blueprint_ready" | "built" | "published" | "unpublished" | "failed";

export interface Website {
  id: string;
  business_id: string;
  subdomain: string;
  url: string | null;
  status: WebsiteStatus;
  version: number;
  quality_score: number | null;
  quality_report: { score: number; publishable: boolean; issues: string[] } | null;
  is_claimed: boolean;
  published_at: string | null;
}

export interface WebsiteSummary extends Website {
  business_name: string;
  template_slug: string | null;
}

export interface Template {
  id: string;
  slug: string;
  name: string;
  category: string;
  version: number;
  description: string | null;
  status: string;
  is_default: boolean;
  pages: { slug: string; title?: string; sections: { component: string; variant: string }[] }[];
  theme: { palette?: Record<string, string> };
  industries: string[];
}

export type ClaimStatus = "pending_verification" | "manual_review" | "approved" | "rejected" | "expired";

export interface Claim {
  id: string;
  business_id: string;
  business_name: string;
  business_city: string | null;
  claimant_name: string;
  claimant_email: string;
  claimant_phone: string | null;
  method: "email" | "sms" | "business_identity";
  status: ClaimStatus;
  risk_score: number;
  risk_factors: string[];
  evidence: Record<string, string>;
  created_at: string;
  verified_at: string | null;
}

export interface PublicSiteInfo {
  subdomain: string;
  business_name: string;
  industry: string | null;
  city: string | null;
  province: string | null;
  url: string | null;
  is_claimed: boolean;
  masked_email: string | null;
  masked_phone: string | null;
  /** An unclaimed draft: no public address. Its owner opens it from a private link. */
  is_private: boolean;
  /** How that link can be sent, or null when there is no contact on record that may be used. */
  link_channel: "sms" | "email" | null;
}

export interface PrivateLinkSent {
  channel: "sms" | "email";
  sent_to: string;
}

export interface Plan {
  code: string;
  name: string;
  description: string | null;
  price_monthly_cents: number;
  currency: string;
  /** What is really charged, when the payment provider doesn't take `currency`. */
  charge: { amount_cents: number; currency: string } | null;
  features: Record<string, boolean | string | number>;
}

export interface ContentBlock {
  section_key: string;
  content: Record<string, unknown>;
  source: string;
  updated_at: string;
}

export interface Lead {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  message: string;
  created_at: string;
  /** Nobody has dealt with it yet. */
  waiting: boolean;
}

export interface CustomerDashboard {
  customer: { id: string; plan: string; status: string; activated_at: string };
  business: Record<string, string | null>;
  website: {
    id: string; subdomain: string; url: string | null; status: string; version: number;
    quality_score: number | null; seo_score: number | null; published_at: string | null;
    /** Saved, but the live website doesn't show the latest change yet; and whether we are still trying to update it. */
    site_waiting: boolean; site_retrying: boolean;
  } | null;
  plan: Plan;
  stats: {
    page_views_30d: number; leads_30d: number; phone_clicks_30d: number;
    /** Last 30 UTC days, oldest first, zero-filled. */
    page_views_daily: { day: string; count: number }[];
  };
  recent_leads: Lead[];
  seo: { score: number; content_gaps: ContentGap[] } | null;
}

export interface Overview {
  kpis: Record<"businesses" | "generate_candidates" | "generated_sites" | "published_sites" | "claimed_sites" | "paid_sites"
    | "monthly_recurring_revenue_cents" | "pending_claims" | "claim_rate" | "paid_conversion_rate"
    | "average_revenue_per_business_cents", number> & { currency: string };
  funnel: Record<string, number>;
  page_views_30d: number;
}

export interface Campaign {
  id: string;
  name: string;
  channel: string;
  status: string;
  target_filter: Record<string, string | number>;
  started_at: string | null;
  created_at: string;
}

export interface CampaignStats {
  outreach_sent: number;
  opens: number;
  clicks: number;
  claims: number;
  conversions: number;
  unsubscribes: number;
}

// --- Phase 2 ---------------------------------------------------------------------------------

export interface Job {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed";
  payload: Record<string, unknown>;
  priority: number;
  attempts: number;
  max_attempts: number;
  run_after: string;
  locked_by: string | null;
  finished_at: string | null;
  last_error: string | null;
  result: Record<string, unknown> | null;
  created_at: string;
}

export interface DayPoint {
  day: string;
  discovered: number;
  generated: number;
  published: number;
  claims_started: number;
  claims_completed: number;
  page_views: number;
  leads: number;
}

export interface TemplatePerformance {
  slug: string; name: string; category: string; sites: number; published: number; claimed: number;
  claim_rate: number; avg_quality: number | null;
}

export interface IndustryBreakdown {
  industry: string; businesses: number; candidates: number; sites: number; claimed: number; avg_score: number | null;
}

export interface AiUsage {
  enabled: boolean;
  models: { task: string; model: string; calls: number; accepted: number; prompt_tokens: number;
    completion_tokens: number; avg_latency_ms: number }[];
  ai_section_share: number;
  tokens_total: number;
  tokens_per_site: number;
  library_images: number;
  library_image_uses: number;
}

export interface ContentGap { key: string; message: string; impact: "high" | "medium" | "low"; section: string | null }

export interface Media {
  id: string; mime_type: string; size_bytes: number; width: number | null; height: number | null;
  alt_text: string | null; created_at: string;
}

// --- Phase 3 ---------------------------------------------------------------------------------

export type Stage = "new" | "contacted" | "qualified" | "won" | "lost";

export interface Contact {
  id: string; name: string; email: string | null; phone: string | null; source: string; stage: Stage;
  value_cents: number | null; tags: string[]; notes: string | null; last_activity_at: string | null; created_at: string;
  lead_score: number | null; lead_temperature: string | null; score_reasons: string[];
  /** Set when automatic messages to this person are off, and who turned them off. */
  messages_stopped_at: string | null; messages_stopped_by: "customer" | "owner" | null;
}

export interface Activity { id: string; type: string; body: string | null; data: Record<string, unknown>; occurred_at: string }

export interface ContactDetail extends Contact { activities: Activity[] }

export interface PipelineStage { stage: Stage; count: number; value_cents: number }

export interface BookingSettings {
  /** `timezone` is "" until the owner picks one, where their address leaves several open. */
  enabled: boolean; timezone: string; timezone_choices: string[]; timezone_needs_choice: boolean; timezone_suggested: string | null;
  upcoming_bookings: number; slot_minutes: number; buffer_minutes: number; lead_time_hours: number;
  max_days_ahead: number; auto_confirm: boolean; weekly_hours: Record<string, string[][]>;
  services: { name: string; duration_minutes: number }[];
  /** Saved, but the live website doesn't show the latest change yet. */
  site_waiting: boolean;
  /** And we are still trying to update it. */
  site_retrying: boolean;
  /** There is a published website for it to show on. */
  site_live: boolean;
}

export interface Appointment {
  id: string; contact_id: string | null; service_name: string; starts_at: string; ends_at: string;
  status: "pending" | "confirmed" | "cancelled" | "completed" | "no_show";
  customer_name: string; customer_email: string | null; customer_phone: string | null; notes: string | null; created_at: string;
  source: "website" | "chat" | "phone" | null; reschedule_count: number;
}

export interface Slot { start: string; label: string }

export interface BookingStarter { slot_minutes: number; services: { name: string; duration_minutes: number }[] }

export interface UnansweredQuestion {
  id: string; question: string; kind: "question" | "booking"; times_asked: number; last_asked_at: string; status: string;
  conversation_id: string | null;
}

export interface EmailDraft { subject: string; body: string }

export interface FollowUp {
  kind: "message" | "approve_booking" | "close_booking" | "answer_question" | "reply" | "check_in";
  title: string; detail: string | null; since: string | null; subject_id: string; times: number | null;
  contact: { id: string; name: string; phone: string | null; email: string | null; messages_stopped: boolean } | null;
  draft: EmailDraft | null;
}

/** Something customers did that shows the business needs it, with what they did as the evidence. */
export interface Need { key: string; title: string; evidence: string; href: string; feature: string | null; included: boolean }

export interface Insights {
  days: number; detailed: boolean; page_views: number;
  inquiries: { total: number; previous: number | null; by_source: Record<string, number> };
  assistant: { conversations: number; left_details: number; answered: number; waiting_questions: number };
  bookings: Record<"total" | Appointment["status"], number>;
  follow_ups_run: number; summary: string[]; needs: Need[];
  common_questions: { topic: string; times: number }[] | null;
  outcomes: { kind: string; label: string; definition: string; count: number }[] | null;
}

export interface TeamMember { id: string; name: string; email: string; accepted_at: string | null; expires_at: string | null }

export interface Team { seats: number; members: TeamMember[] }

/** `value` is null when it can't be known yet; `missing` then says why. */
export interface PlatformMetric {
  key: string; label: string; value: number | null; unit: "count" | "percent" | "money" | "micros"; definition: string; missing: string | null;
}

export interface PlatformMetrics {
  days: number; currency: string; ai_cost_currency: string; sections: { key: string; title: string; metrics: PlatformMetric[] }[];
}

export interface ChatbotSettings { enabled: boolean; greeting: string; handoff_message: string; collect_leads: boolean; notify_owner: boolean; site_waiting: boolean; site_retrying: boolean; site_live: boolean }

export interface ChatbotUsage { month: string; answered: number; missed: number; limit: number | null; remaining: number | null }

export interface KnowledgeEntry { id: string; source: "website" | "custom"; section: string | null; title: string; content: string; updated_at: string }

export interface Conversation { id: string; message_count: number; lead_captured: boolean; contact_id: string | null; started_at: string; last_message_at: string }

export interface ConversationDetail extends Conversation { messages: { role: string; content: string; strategy: string | null; created_at: string }[] }

export interface FeatureAccess { plan: string; features: Record<string, boolean>; role: "owner" | "staff" }

// --- Phase 4 ---------------------------------------------------------------------------------

export interface AutomationAction { type: string; subject?: string; body?: string; stage?: string; tag?: string }

export interface Automation {
  id: string; name: string; trigger: string; config: Record<string, number>; conditions: Record<string, unknown>;
  actions: AutomationAction[]; enabled: boolean; preset_key: string | null; created_at: string;
}

export interface Preset { key: string; name: string; trigger: string; config: Record<string, number>; conditions: Record<string, unknown>; actions: AutomationAction[] }

export interface AutomationRun { id: string; rule_id: string; subject_type: string; status: string; results: { type: string; status: string; reason?: string }[]; created_at: string }

export interface VoiceSettings { enabled: boolean; phone_number: string | null; forward_number: string | null; take_messages: boolean }

export interface Call {
  id: string; caller_number: string | null; is_test: boolean; status: string; outcome: string | null; summary: string | null;
  transcript: { speaker: string; text: string }[]; started_at: string; duration_seconds: number | null;
}

export interface ApiKey { id: string; name: string; prefix: string; read_only: boolean; last_used_at: string | null; created_at: string; key?: string }

export interface Webhook { id: string; url: string; events: string[]; active: boolean; consecutive_failures: number; created_at: string }

export interface Delivery { id: string; endpoint_id: string; event_type: string; status: string; attempts: number; response_status: number | null; last_error: string | null; created_at: string }

// --- Phase 5 ---------------------------------------------------------------------------------

export interface PresenceAsset { name: string; label: string; width: number; height: number; tier: "basic" | "full"; locked: boolean }

export interface PresencePost { key: string; title: string; caption: string; card_headline: string; card_subline: string }

export interface GooglePack {
  name: string; name_issues: string[]; primary_category: string | null; additional_categories: string[];
  description: string; description_issues: string[]; website: string; phone: string | null; address: string | null;
  hours: string[]; hours_missing: boolean; services: { name: string; description: string }[];
  posts: { key: string; text: string; button: string }[]; checklist: { key: string; label: string }[];
}

export interface SeoProfile {
  nap: { name: string; address: string | null; phone_local: string | null; phone_international: string | null };
  consistency_issues: string[]; keywords: { phrase: string; page: string }[];
  citations: { key: string; name: string; url: string; why: string; status: "listed" | "missing" | "unknown" }[];
  site_score: number | null; content_gaps: { key: string; message: string; impact: string }[];
}

export interface PresenceKit {
  version: number; generated_at: string; brand: Record<string, string>; tiers: { basic: boolean; full: boolean };
  assets: PresenceAsset[]; social: { bios: Record<string, string>; hashtags: string[]; posts: PresencePost[] };
  google: GooglePack | null; seo: SeoProfile | null; checklist: Record<string, string>;
}

export interface DnsRecordRow { type: string; name: string; value: string; purpose: string; priority?: number; required?: boolean }

export interface MailSummary {
  status: "dns_pending" | "active" | "suspended"; dns_missing: string[]; dns_checked_at: string | null;
  addresses: { id: string; address: string; kind: "mailbox" | "forward"; display_name: string | null; forward_to: string[] }[];
  client_settings: { incoming: string; outgoing: string; username: string };
}

export interface CustomDomainRow {
  id: string; domain: string; status: "pending" | "verified" | "failed"; serve_website: boolean;
  verified_at: string | null; last_checked_at: string | null; last_error: string | null;
  records: DnsRecordRow[]; email: MailSummary | null;
}

/** Private claim link (A7): `/start/<token>`. */
export interface StartDetails {
  name: string;
  description: string | null;
  address: string | null;
  facebook: string | null;
  services: string[];
  phone: string | null;
  email: string | null;
}

export interface StartInfo {
  business_name: string;
  industry: string | null;
  city: string | null;
  province: string | null;
  status: "ready" | "claimed";
  expires_at: string;
  preview_url: string;
  masked_email: string | null;
  masked_phone: string | null;
  details: StartDetails;
  pending_claim: string | null;
  /** When the claim our team is checking was confirmed. */
  pending_claim_since: string | null;
}

/** Claim assistant (A7c) reply on a private claim link. */
/** GumaChat on the home page. `action`: the next step to offer; `ask_contact`: it wants a name and a number or email. */
export interface GumaChatReply { reply: string; action: { label: string; href: string } | null; ask_contact: boolean; passed_on: boolean }

export interface AssistantReply {
  session_token: string;
  reply: string;
  strategy: "greeting" | "llm" | "retrieval" | "handoff" | "person";
  handed_off: boolean;
  ai: boolean;
}

// --- Pipeline (outbound engine) ---
export type ProspectStage = "new" | "contacted" | "engaged" | "conversation" | "claimed" | "won" | "lost" | "do_not_contact";

export interface PipelineSummary {
  stages: Record<ProspectStage, number>; ready: number;
  auto_compile_enabled: boolean; auto_compiled_today: number; auto_compile_daily_limit: number;
}

export interface ProspectRow {
  business_id: string; business_name: string; city: string | null; industry: string | null;
  stage: ProspectStage; score: number | null; score_reasons: unknown[]; channels: string[];
  last_touch_at: string | null; stage_changed_at: string;
}

export interface ProspectActivity {
  id: string; type: string; source: "system" | "manual" | "dialer" | "ai";
  data: Record<string, unknown>; occurred_at: string;
}

export interface ProspectDetail extends ProspectRow { timeline: ProspectActivity[] }

export type StepChannel = "sms" | "email" | "ai_call" | "call_task";
export type StepWhen = "enrolled" | "not_opened" | "clicked_not_claimed" | "claim_abandoned" | "no_engagement" | "call_interested";

export interface PlaybookStep {
  key: string; channel: StepChannel; when: StepWhen; hours?: number; ref?: string; min_score?: number;
  subject?: string; body?: string; title?: string; script?: string;
}

export interface PlaybookStepStats { key: string; channel: string; when: string; sent: number; skipped: number; failed: number; retrying: number }

export interface Playbook {
  id: string; name: string; active: boolean; max_days: number; steps: PlaybookStep[];
  enrollments: Record<string, number>; step_stats: PlaybookStepStats[];
}

export interface PipelineTask {
  id: string; title: string; due_at: string; done_at: string | null;
  business_id: string | null; business_name: string | null; phone: string | null;
}

export interface OutboundStatus {
  engine_enabled: boolean; auto_compile_enabled: boolean; email_backend: string;
  sms_backend: string; sms_ready: boolean; sms_replies_ready: boolean;
  dialer: { provider: string; connected: boolean; detail: string }; call_results_ready: boolean;
  daily_enrollment_limit: number; max_touches_per_week: number; quiet_hours_start: number; quiet_hours_end: number;
  last_run_at: string | null; last_run_status: string | null; last_run_result: Record<string, number | string> | null;
}

export interface DraftRow {
  website_id: string; business_id: string; business_name: string; subdomain: string;
  ready: boolean; approved: boolean; issues: string[]; reviewed_at: string | null;
  images: Record<string, string>; capture_error: string | null;
}

// --- Administration ---
export interface StaffUser extends User { last_login_at: string | null; created_at: string }

export interface AuditEntry {
  id: string; actor_id: string | null; actor_role: string | null; action: string;
  entity_type: string; entity_id: string | null; data: Record<string, unknown>;
  ip_address: string | null; created_at: string;
}

export interface SeoSummary { page_title: string; meta_description: string; keywords: string[]; local_keywords: string[]; seo_score: number }

export interface DeploymentRow {
  id: string; version: number; status: string; file_count: number; size_bytes: number;
  error: string | null; started_at: string; finished_at: string | null;
}

// --- Billing ---
export interface BillingSettings {
  currencies: { code: string; name: string; symbol: string; enabled: boolean }[];
  default_currency: string;
  /** For businesses outside the Philippines whose campaign has no currency of its own. */
  home_currency: string;
  abroad_currency: string;
  pesos_per_usd: number;
  plans: { code: string; name: string; prices: Record<string, number> }[];
  online_payment: boolean;
  /** What the payment provider takes; prices in another currency are charged as their value in pesos. */
  charged_in: string[];
  updated_at: string | null;
}

export interface PaymentRow {
  id: string; plan_code: string; purpose: "upgrade" | "renewal"; status: "pending" | "paid" | "expired";
  amount_cents: number; currency: string; checkout_url: string | null; paid_at: string | null; created_at: string;
}

export interface Billing {
  online_payment: boolean;
  subscription: { plan_code: string; status: "active" | "past_due" | "canceled"; provider: string; current_period_end: string | null };
  pending_payment: PaymentRow | null;
  payments: PaymentRow[];
}

export type PhotoReviewStatus = "pending" | "approved" | "rejected";

/** A library photograph as staff review it. */
export interface LibraryPhoto {
  id: string;
  industry: string | null;
  category: string;
  variant: number | null;
  /** What the photograph was asked to show. */
  scene: string | null;
  /** Which businesses may get it: some scenes only belong in the Philippines, others only elsewhere. */
  used_for: "everywhere" | "home" | "abroad";
  review_status: PhotoReviewStatus;
  usage_count: number;
  created_at: string;
}

export interface PhotoLibraryOverview {
  backend: string;
  photos_in_use: boolean;
  industries: { industry: string; label: string; wanted: number; approved: number; pending: number; rejected: number }[];
  without_scenes: string[];
}

// --- Business taxonomy (backend/app/schemas/taxonomy.py) ---------------------------------------------------
export interface CategoryBrief {
  key: string;
  name: string;
  seller_name: string;
  description: string;
  examples: string[];
  path: string[];
  industry: string;
  has_children: boolean;
}

export interface WebsitePlan {
  template_category: string | null;
  pages: { role: string; title: string }[];
  planned_pages: string[];
  features: { key: string; label: string; available: boolean; note: string }[];
}

export type OfferingKind = "product" | "service";
export interface Offering { name: string; kind: OfferingKind }

export interface ClassificationResult {
  run_id: string;
  tier: "high" | "medium" | "low" | "none";
  confidence: number;
  primary: CategoryBrief | null;
  secondary: CategoryBrief[];
  alternatives: CategoryBrief[];
  evidence: string[];
  question: { key: string; prompt: string; kind: "choice" | "text"; options: string[] } | null;
  offerings: Offering[];
  attributes: Record<string, string[]>;
  website: WebsitePlan | null;
  engine: string;
}

export interface CategoryDetail extends CategoryBrief {
  names: Record<string, string>;
  website: WebsitePlan | null;
  children: CategoryBrief[];
}

export interface CategorySearchResult { category: CategoryBrief; matched: string }

export interface TaxonomyAlias { term: string; kind: "term" | "broad" | "local"; language: string | null; country: string | null; source: string }

export interface AdminTaxonomyNode {
  key: string;
  name: string;
  seller_name: string;
  description: string;
  examples: string[];
  parent_key: string | null;
  industry_key: string;
  template_category: string | null;
  services: string[][];
  countries: string[];
  is_active: boolean;
  revision: number;
  source: string;
  businesses: number;
  aliases: TaxonomyAlias[];
  names: Record<string, string>;
  website: WebsitePlan | null;
  has_own_website_plan: boolean;
  codes: { system: string; revision: string; code: string; title: string; relation: string }[];
}

export interface TaxonomyOverview {
  categories: number;
  active_categories: number;
  terms: number;
  questions: number;
  classified_businesses: number;
  confirmed_businesses: number;
  code_sets: { system: string; revision: string; codes: number; source: string; imported_at: string | null }[];
  mappings: number;
  runs_by_tier: Record<string, number>;
  feedback: Record<string, number>;
  seller_kept_suggestion: number | null;
  unreviewed_feedback: number;
}

export interface ClassificationFeedbackItem {
  id: string;
  run_id: string | null;
  business_id: string | null;
  suggested_key: string | null;
  chosen_key: string | null;
  kind: string;
  comment: string | null;
  created_at: string;
  reviewed_at: string | null;
  description: string | null;
}
