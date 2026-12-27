"""Application settings, loaded from environment variables (12-factor)."""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# backend/app/core/config.py -> repository root
REPO_ROOT = Path(__file__).resolve().parents[3]

_INSECURE_DEFAULT_SECRET = "change-me-in-production"


class Mailbox(BaseModel):
    """One mailbox that sends outreach email (a real inbox on its own domain, never a bulk-mail relay)."""

    address: str
    name: str = ""  # shown as the From name; falls back to SENDER_NAME
    smtp_host: str
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    imap_host: str | None = None  # read for bounces and complaints (bounce intake); optional
    imap_port: int = 993
    imap_user: str | None = None  # defaults to smtp_user
    imap_password: str | None = None  # defaults to smtp_password
    daily_cap: int = Field(default=40, ge=0)  # emails a day once warmed up
    warmup_start: date | None = None  # first sending day; the cap grows 2 a day from 4 (None: no ramp)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Application -------------------------------------------------------
    app_name: str = "GumaNext"  # API title and the staff console
    brand_name: str = "GumaNext"  # what owners and the public see (app/core/brand.py)
    brand_tagline: str = "The Next Step for Every Business"
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    log_json: bool = False

    # --- Persistence -------------------------------------------------------
    database_url: str = "postgresql+psycopg://gumanext:gumanext@localhost:5432/gumanext"
    database_pool_size: int = 10
    database_echo: bool = False
    redis_url: str | None = None

    # --- Security ----------------------------------------------------------
    jwt_secret_key: str = _INSECURE_DEFAULT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:3000"])

    # --- Public URLs -------------------------------------------------------
    frontend_url: str = "http://localhost:3000"
    api_public_url: str = "http://localhost:8000"
    # {subdomain} is substituted. Production: https://{subdomain}.gumanext.dev/
    site_url_template: str = "http://localhost:8080/{subdomain}/"
    public_site_domain: str = "gumanext.dev"  # provisional (2026-12-20); the final domain is undecided

    # --- Custom domains (Phase 5) ------------------------------------------
    # Owners point www.<domain> here (CNAME) and the bare domain at custom_domain_ipv4 (A record),
    # both reaching the TLS edge (Caddy on-demand certificates, see infrastructure/caddy).
    custom_domain_cname_target: str = "domains.gumanext.dev"
    custom_domain_ipv4: str | None = None
    custom_domain_scheme: Literal["https", "http"] = "https"
    max_custom_domains: int = 3
    domain_pending_days: int = 7  # unverified domains are released after this, so nobody can squat a name
    domain_recheck_hours: int = 24

    # --- Business email (Phase 5) --------------------------------------------
    # "stalwart": self-hosted Stalwart mail server managed through its JMAP API; "disabled": email is
    # honestly unavailable (endpoints answer 503).
    mail_provider: Literal["disabled", "stalwart"] = "disabled"
    stalwart_url: str = "http://stalwart:8080"
    stalwart_username: str = "admin"
    stalwart_secret: str | None = None
    mail_client_host: str = "mail.gumanext.dev"  # what owners enter in their mail apps (IMAP/SMTP)
    mailbox_quota_mb: int = 2048

    # --- Filesystem / storage ---------------------------------------------
    templates_dir: Path = REPO_ROOT / "templates"
    generated_sites_dir: Path = REPO_ROOT / "generated-sites"
    storage_backend: Literal["local", "s3"] = "local"
    s3_endpoint_url: str | None = None
    s3_bucket: str = "gumanext-sites"
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_region: str = "us-east-1"

    # --- Hosts without a web server for sites or an always-on worker (docs/STAGING_VERCEL.md) ---
    serve_stored_sites: bool = False  # serve published sites from storage at /sites/<subdomain>/ (else nginx does)
    run_jobs_in_requests: bool = False  # run due jobs before answering a request that changed something
    request_jobs_seconds: float = Field(default=20.0, gt=0)  # start no further job in that request after this long

    # --- Notifications -----------------------------------------------------
    email_backend: Literal["console", "smtp"] = "console"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = False
    email_from: str = "GumaNext <hello@gumanext.dev>"
    # SMS: "console" only logs (playbook SMS steps are skipped); "http" posts each text to your SMS gateway.
    sms_backend: Literal["console", "http"] = "console"
    sms_gateway_url: str | None = None  # receives POST {"to": "+639...", "message": "...", "sender": "..."}
    sms_gateway_token: str | None = None  # sent as "Authorization: Bearer ..."
    sms_sender_id: str | None = None
    sms_inbound_token: str | None = None  # the gateway presents it when it forwards replies (STOP = opt out)

    # --- Business rules ----------------------------------------------------
    score_generate_threshold: int = 60
    claim_token_ttl_hours: int = 48
    password_reset_ttl_minutes: int = 60
    team_invite_ttl_hours: int = Field(default=72, ge=1)  # an owner's invitation to a staff member
    # Who hears that a claim needs checking, comma-separated. Empty: every active admin and operator.
    staff_alert_emails: str = ""
    claim_max_verification_attempts: int = 5
    claim_manual_review_threshold: int = 60
    claim_rate_limit_per_hour: int = 5
    login_rate_limit_per_quarter_hour: int = 20  # sign-ins from one address
    claim_link_ttl_days: int = 21  # private claim links in outreach emails (A7); each email issues a fresh one
    preview_capture_backend: Literal["none", "playwright"] = "none"  # draft preview images for emails (A7b)
    claim_assistant_enabled: bool = True  # AI chat beside the draft on claim links (A7c); facts-only without AI
    default_country_code: str = "63"  # Philippines

    # --- Live discovery (Guma OS port step 3) ------------------------------
    google_maps_api_key: str | None = None  # Places API (New), billing-enabled project
    overpass_endpoint: str = "https://overpass-api.de/api/interpreter"
    discovery_user_agent: str = "GumaNextBot/1.0 (+https://gumanext.dev/bot)"
    duckdb_extension_dir: str | None = None  # Overture source: DuckDB's httpfs extension; None: ~/.duckdb
    discovery_allow_fixture: bool | None = None  # default: on outside production
    discovery_query_delay_seconds: float = 1.5  # pause between campaign queries (Overpass fair use): keep it

    # --- Phone line lookup (US AI calls: confirmed business landlines only; each lookup is billed) ---
    line_lookup_provider: Literal["none", "twilio"] = "none"
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None

    # --- Contact enrichment (Guma OS port step 4) --------------------------
    enrich_after_discovery: bool = True  # queue enrichment for each newly discovered business
    enrich_allow_rdap: bool = False  # free, but tells a registry which domains we look at: opt in
    rdap_base_url: str = "https://rdap.org/domain"
    hunter_api_key: str | None = None
    enrich_allow_hunter: bool = False  # a key alone never turns on a paid tier
    enrich_paid_min_score: int = 80  # paid tiers only for businesses scoring at least this
    hunter_min_confidence: int = 50
    hunter_cost_micros: int = 0  # your plan's price per request, in millionths (e.g. 49000 = 0.049)

    # --- Outbound dialer (parked until GumaDial's Integration API: docs/OUTREACH_DIALER_BRIDGE_PLAN.md) ---
    # Payments. "manual": plan changes are free and immediate (no money moves). "paymongo": a paid plan needs a
    # paid checkout (GCash, Maya, cards), prepaid month by month.
    payment_provider: Literal["manual", "paymongo"] = "manual"
    paymongo_secret_key: str | None = None  # sk_test_... or sk_live_...
    paymongo_webhook_secret: str | None = None  # whsk_..., from the webhook you register with PayMongo
    paymongo_api_url: str = "https://api.paymongo.com/v1"
    paymongo_payment_methods: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["gcash", "paymaya", "card"])
    billing_period_days: int = Field(default=30, ge=1)
    billing_renewal_notice_days: int = Field(default=5, ge=0)  # the renewal link is emailed this long before
    billing_grace_days: int = Field(default=5, ge=0)  # unpaid this long after the period ends: back to Free

    # Where AI call agents place calls (playbook `ai_call` steps). "none": those steps are skipped.
    dialer_provider: Literal["none", "vicidial", "gumadial"] = "none"
    dialer_inbound_token: str | None = None  # the dialer presents it when it reports a call's result
    vicidial_api_url: str | None = None  # e.g. https://dialer.example/vicidial/non_agent_api.php
    vicidial_user: str | None = None  # an API-enabled VICIdial user (level 8+, may modify leads and lists)
    vicidial_pass: str | None = None
    vicidial_list_id: str = "999"  # the list the AI agent's campaign dials
    vicidial_campaign_id: str | None = None
    vicidial_dnc_campaign_id: str = "SYSTEM_INTERNAL"  # the do-not-call list our opt-outs are added to
    vicidial_add_to_hopper: bool = True  # dial new leads promptly (the campaign's own calling hours still apply)
    # Your campaign's own statuses, e.g. {"AIYES": "CONNECTED_INTERESTED"}
    vicidial_status_map: dict[str, str] = Field(default_factory=dict)
    gumadial_base_url: str | None = None
    gumadial_token: str | None = None
    call_not_interested_cooldown_days: int = Field(default=90, ge=0)

    # --- Outbound engine (docs/OUTBOUND_ENGINE_PLAN.md) ---------------------
    auto_compile_enabled: bool = False  # build private draft sites for qualifying discovered businesses, unattended
    auto_compile_daily_limit: int = Field(default=50, ge=0)  # new auto drafts per day (Philippine time)
    outbound_engine_enabled: bool = False  # run playbooks: enroll ready prospects and send follow-ups unattended
    outbound_daily_enrollment_limit: int = Field(default=100, ge=0)  # new playbook enrollments per day
    outbound_max_touches_per_week: int = Field(default=3, ge=1, le=14)  # emails/SMS per prospect, all channels
    outbound_quiet_hours_start: int = Field(default=20, ge=0, le=23)  # Philippine time; no sends from ...
    outbound_quiet_hours_end: int = Field(default=8, ge=0, le=23)  # ... until this hour

    # --- English-market email test (founder/email-test-plan.md) -------------
    # Off by default. Nothing is enrolled or sent for it until it is switched on, the sender details below are
    # filled in, and an admin has marked the country's email rule "reviewed" (contact rules).
    email_test_enabled: bool = False
    email_test_countries: str = "US"  # comma-separated ISO codes; add NZ only after a lawyer clears it
    # Industries to include (comma-separated keys); empty means all. The photo library is still Philippine in style
    # (food, shops), so start with trades whose photos look the same anywhere.
    email_test_industries: str = ""
    email_test_daily_enrollment_limit: int = Field(default=200, ge=0)
    email_test_total_limit: int = Field(default=6000, ge=0)  # businesses enrolled in the whole test
    email_test_weekdays_only: bool = True  # business-local Monday to Friday
    email_test_min_sample: int = Field(default=100, ge=1)  # emails sent before the stop rules below apply
    email_test_max_bounce_rate: float = Field(default=0.02, ge=0, le=1)  # hard bounces / emails sent: pause above
    email_test_max_complaint_rate: float = Field(default=0.001, ge=0, le=1)  # spam complaints / emails sent
    # Who the email says it is from (CAN-SPAM and similar rules). Emails to a business outside the home country
    # are held, not sent, until both are set.
    sender_name: str = ""
    sender_postal_address: str = ""
    # Mailboxes that send the test: a JSON array of Mailbox objects (see Mailbox below). Empty: the single SMTP
    # account above, which the test refuses to use.
    email_mailboxes: str = ""
    outreach_open_tracking: bool = True  # the 1x1 open pixel; never added to emails for a business abroad

    # --- AI content (Phase 2; local, OpenAI-compatible: vLLM / Ollama / llama.cpp) ---
    ai_enabled: bool = False
    llm_base_url: str = "http://localhost:8001/v1"
    llm_api_key: str | None = None
    llm_primary_model: str = "qwen2.5-14b-instruct"  # copywriting (doc 07 primary)
    llm_secondary_model: str = "deepseek-r1-distill-qwen-14b"  # review / rewrite (doc 07 secondary)
    ai_review_enabled: bool = True
    llm_timeout_seconds: float = 120.0
    llm_chat_timeout_seconds: float = 45.0  # live website chat; batch generation uses llm_timeout_seconds
    llm_json_mode: bool = True
    # What the model costs, in millionths of `ai_cost_currency` per 1,000 tokens (e.g. 150 = 0.00015). Used only to
    # estimate; leave empty while unknown, so reports say "not set" instead of showing zero.
    llm_input_cost_micros_per_1k_tokens: int | None = Field(default=None, ge=0)
    llm_output_cost_micros_per_1k_tokens: int | None = Field(default=None, ge=0)
    ai_cost_currency: str = "USD"
    # A ceiling on model calls by assistants each UTC day. Past it they still answer, by looking up the owner's own
    # text instead of calling the model. 0 stops the model. Placeholders until a pilot shows normal use.
    ai_daily_actions_per_business: int = Field(default=300, ge=0)
    ai_daily_actions_total: int = Field(default=10000, ge=0)
    # Running costs a person knows and the platform can't measure, per month in the default plan currency's cents.
    # Shown in the investor numbers; empty: "not set".
    monthly_hosting_cost_cents: int | None = Field(default=None, ge=0)
    monthly_support_cost_cents: int | None = Field(default=None, ge=0)
    # The free AI helper: switch the website chat on for every site at claim (and by `enable-free-chat` for sites
    # already claimed). Off until the chat model is hosted and the claim page says the helper is on
    # (docs/FREE_AI_HELPER_SCOPE.md). Owners can still switch the chat on themselves in the portal.
    free_ai_helper_enabled: bool = False
    # Content quality gates for AI copy (doc 07). Flesch reading ease target; the effective gate per section
    # is min(target, readability of the template copy it would replace) - AI copy may never read worse.
    content_min_readability: float = 50.0
    content_max_spam: int = 10
    embedding_model: str = "BAAI/bge-m3"

    # --- Image factory (Phase 2) ----------------------------------------------
    # procedural: deterministic SVG artwork in the template palette (zero cost, always available)
    # comfyui: photographs from a ComfyUI server (docs/COMFYUI.md)
    # http: OpenAI-compatible /images/generations on a local FLUX/SDXL server (LocalAI)
    image_backend: Literal["procedural", "comfyui", "http"] = "procedural"
    comfyui_url: str = "http://127.0.0.1:8188"
    comfyui_workflow: Path | None = None  # an "Export (API)" file; default: app/agents/comfyui/z-image-turbo.json
    comfyui_timeout_seconds: float = 600.0  # per image, queueing included; then the site gets procedural artwork
    image_api_url: str = "http://localhost:8002/v1"
    image_model: str = "black-forest-labs/FLUX.1-schnell"
    image_library_variants: int = 3  # distinct artwork images per (industry, category) before reuse
    # Photographs are made ahead of time (`python -m app.cli photo-library`) and reviewed by staff; a site only ever
    # gets one that was approved. This is how many each industry gets, one per scene in
    # photo_scenes.json: up to this many that suit businesses at home, and as many that suit those abroad.
    photo_library_size: int = Field(default=8, ge=1, le=20)
    # A photograph says "this is a dental clinic". When we are not sure what the business is, it gets artwork,
    # which fits anything. Confidence: 0.9+ the listing named its industry; 0.7 one clear word in its name
    # ("... Construction"); 0.65 only a vague word ("... Clinic", "... Trading"); 0.3 nothing matched.
    photo_min_industry_confidence: float = Field(default=0.7, ge=0, le=1)
    # Business classification (docs/TAXONOMY.md): at or above high, the seller is shown one category to confirm;
    # at or above medium, alternatives too; below, a question first. Tune against `taxonomy-eval` and feedback.
    classification_high_confidence: float = Field(default=0.75, ge=0, le=1)
    classification_medium_confidence: float = Field(default=0.55, ge=0, le=1)
    max_upload_mb: int = 5

    # --- Automation, voice receptionist and integrations (Phase 4) ----------
    # Shared secret the telephony gateway (Asterisk + Whisper + Piper adapter) sends as X-Voice-Gateway-Token.
    voice_gateway_token: str | None = None
    webhook_allow_private: bool = False  # True only for local development (targets on localhost / LAN)
    webhook_timeout_seconds: float = 10.0
    webhook_max_attempts: int = 6
    webhook_disable_after_failures: int = 20

    # --- Bootstrap ---------------------------------------------------------
    first_admin_email: str = "admin@gumanext.dev"
    first_admin_password: str = "ChangeMe!2026"

    @field_validator("cors_origins", "paymongo_payment_methods", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _enforce_production_secrets(self) -> Settings:
        if self.environment == "production" and self.jwt_secret_key == _INSECURE_DEFAULT_SECRET:
            raise ValueError("JWT_SECRET_KEY must be set in production")
        return self

    def site_url(self, subdomain: str) -> str:
        return self.site_url_template.format(subdomain=subdomain)

    @property
    def mailboxes(self) -> list[Mailbox]:
        if not self.email_mailboxes.strip():
            return []
        return TypeAdapter(list[Mailbox]).validate_json(self.email_mailboxes)

    @property
    def email_test_country_codes(self) -> frozenset[str]:
        return frozenset(c.strip().upper() for c in self.email_test_countries.split(",") if c.strip())

    @property
    def email_test_industry_keys(self) -> frozenset[str]:
        return frozenset(k.strip() for k in self.email_test_industries.split(",") if k.strip())

    @property
    def sender_ready(self) -> bool:
        """Who the email says it is from is filled in, so a message to a business abroad may be sent."""
        return bool(self.sender_name.strip() and self.sender_postal_address.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
