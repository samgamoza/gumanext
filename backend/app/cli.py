"""Operational commands (also used by Kubernetes Jobs/CronJobs).

    python -m app.cli seed [--demo]
    python -m app.cli sync-templates
    python -m app.cli create-admin EMAIL PASSWORD
    python -m app.cli generate [--limit N] [--publish]     # synchronous factory batch: private drafts (small runs)
    python -m app.cli enqueue [--limit N] [--publish]      # queue a batch of private drafts for the workers
    python -m app.cli worker [--once]                      # factory worker: jobs + event outbox relay
    python -m app.cli dispatch-outreach
    python -m app.cli photo-library [--industry KEY] [--redo-rejected]   # make library photographs for staff review
    python -m app.cli taxonomy-seed                        # add the seed taxonomy's new categories; link businesses
    python -m app.cli taxonomy-eval                        # classifier accuracy on the labeled examples
    python -m app.cli taxonomy-import-codes --system ISIC --revision 5 --file F.csv --source URL
    python -m app.cli taxonomy-import-mappings --file F.csv  # category,system,revision,code[,relation,note]
    python -m app.cli suppress add|remove|list [VALUE] [--domain] [--reason R] [--note TEXT]
    python -m app.cli backfill-prospects                   # build the sales CRM from history (idempotent)
    python -m app.cli rescore-prospects                    # nightly: outbound priority decays with time
    python -m app.cli outbound-tick                        # one outbound engine pass now (even if switched off)
    python -m app.cli bounce-intake                        # read bounces and spam reports from the mailboxes now
    python -m app.cli email-test-report                    # the English-market email test's numbers
    python -m app.cli enable-free-chat [--limit N]         # the free AI helper on sites claimed before it existed
    python -m app.cli chat-digest                          # the weekly "what your assistant did" emails now
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.seed import seed_all
from app.db.session import SessionLocal
from app.domains.outreach.suppression import SuppressionKind, SuppressionReason
from app.domains.publishing.enums import DeploymentStatus
from app.domains.website_factory.enums import WebsiteStatus
from app.models import Business, Deployment, Website
from app.schemas.website import GenerateBatchRequest
from app.services.asset_service import AssetService
from app.services.auth_service import AuthService
from app.services.crm_service import CrmService
from app.services.outreach_service import OutreachService
from app.services.prospect_service import ProspectService
from app.services.publishing_service import PublishingService
from app.services.site_pipeline import SitePipeline, is_publishable
from app.services.support import SYSTEM
from app.services.suppression_service import SuppressionService
from app.services.template_service import TemplateService
from app.services.website_service import WebsiteService
from app.workers.factory_worker import FactoryWorker

logger = logging.getLogger("gumanext.cli")


def cmd_enable_free_chat(db: Session, settings, limit: int) -> dict[str, int]:
    """Turn the website assistant on for claimed, published sites whose owner never touched it. Republishes each."""
    from app.models import Customer
    from app.services.chatbot_service import ChatbotService

    if not settings.free_ai_helper_enabled:
        return {"enabled": 0, "skipped": 0, "error": 1}  # switch FREE_AI_HELPER_ENABLED on first
    done = skipped = 0
    businesses = db.scalars(select(Business).join(Customer, Customer.business_id == Business.id)
                            .join(Website, Website.business_id == Business.id)
                            .where(Website.status == WebsiteStatus.PUBLISHED).limit(limit)).all()
    for business in businesses:
        try:
            if ChatbotService(db, settings).enable_existing(business, SYSTEM):
                done += 1
            else:
                skipped += 1
        except Exception:  # noqa: BLE001 - one site's problem must not stop the rest
            db.rollback()
            logger.exception("could not enable the assistant for %s", business.id)
            skipped += 1
    return {"enabled": done, "skipped": skipped}


def cmd_generate(limit: int, publish: bool) -> dict[str, int]:
    """Factory batch in this process: private drafts for the top candidates, or live sites with `publish`."""
    settings = get_settings()
    stats = {"generated": 0, "published": 0, "failed": 0}
    with SessionLocal() as db:
        pipeline = SitePipeline(db, settings)
        for business_id in pipeline.candidates(limit):
            try:
                built = pipeline.build(db.get(Business, business_id), publish=publish)
                db.commit()
                stats["generated"] += 1
                stats["published"] += built.published
            except Exception:
                logger.exception("generation failed for %s", business_id)
                db.rollback()
                stats["failed"] += 1
        if publish:
            # Retry sites whose publishing was asked for and failed. Other drafts are private: never touch them.
            failed = select(Deployment.website_id).where(Deployment.status == DeploymentStatus.FAILED)
            pending = db.scalars(select(Website).where(
                Website.status == WebsiteStatus.BLUEPRINT_READY, Website.id.in_(failed)).limit(limit)).all()
            for website in pending:
                if not is_publishable(website):
                    continue
                try:
                    PublishingService(db, settings).publish(website, SYSTEM)
                    db.commit()
                    stats["published"] += 1
                except Exception:
                    logger.exception("publish failed for %s", website.subdomain)
                    db.rollback()
                    stats["failed"] += 1
    return stats


def cmd_suppress(db: Session, args: argparse.Namespace) -> object:
    service = SuppressionService(db)
    kind = SuppressionKind.DOMAIN if args.domain else SuppressionKind.EMAIL
    if args.action == "list":
        return [{"kind": s.kind.value, "value": s.value, "reason": s.reason, "note": s.note,
                 "created_at": s.created_at} for s in service.list()]
    if args.action == "check":
        match = service.match(args.value)
        return {"email": args.value, "suppressed": match is not None,
                "matched": f"{match.kind.value}:{match.value}" if match else None}
    if args.action == "add":
        entry, created = service.add(kind, args.value, args.reason, SYSTEM, note=args.note)
        return {"added": created, "kind": entry.kind.value, "value": entry.value}
    return {"removed": service.remove(kind, args.value, SYSTEM)}


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    parser = argparse.ArgumentParser(prog="gumanext")
    sub = parser.add_subparsers(dest="command", required=True)
    seed = sub.add_parser("seed")
    seed.add_argument("--demo", action="store_true", help="also create fictional demo businesses")
    sub.add_parser("sync-templates")
    admin = sub.add_parser("create-admin")
    admin.add_argument("email")
    admin.add_argument("password")
    gen = sub.add_parser("generate")
    gen.add_argument("--limit", type=int, default=100)
    gen.add_argument("--publish", action="store_true")
    sub.add_parser("dispatch-outreach")
    photos = sub.add_parser("photo-library", help="make the photographs each industry is still missing; they then "
                                                   "wait for staff review (docs/COMFYUI.md)")
    photos.add_argument("--industry", action="append", help="only this industry (repeatable); default: all")
    photos.add_argument("--redo-rejected", action="store_true", help="make rejected photographs again")
    sub.add_parser("taxonomy-seed", help="add what the seed taxonomy has and the database lacks (docs/TAXONOMY.md)")
    sub.add_parser("taxonomy-eval", help="measure the classifier on the labeled examples")
    codes = sub.add_parser("taxonomy-import-codes", help="import an official classification from its publisher's "
                                                         "CSV (columns code,title[,level,parent_code])")
    codes.add_argument("--system", required=True, help="PSIC, ISIC, NAICS, UKSIC, NACE or ANZSIC")
    codes.add_argument("--revision", required=True, help='as published, e.g. "2019" or "5"')
    codes.add_argument("--file", required=True)
    codes.add_argument("--source", required=True, help="where the file came from (URL and date)")
    codes.add_argument("--effective-from", help="YYYY-MM-DD")
    codes.add_argument("--dry-run", action="store_true", help="check the file, write nothing")
    maps = sub.add_parser("taxonomy-import-mappings", help="link categories to imported official codes "
                                                           "(columns category,system,revision,code[,relation,note])")
    maps.add_argument("--file", required=True)
    maps.add_argument("--dry-run", action="store_true")
    sub.add_parser("rescore-leads", help="backfill/refresh lead scores without firing alerts (nightly)")
    sub.add_parser("backfill-prospects", help="build sales CRM prospects and timelines from history (idempotent)")
    sub.add_parser("rescore-prospects", help="refresh outbound priority scores; engagement decays (nightly)")
    sub.add_parser("outbound-tick", help="run one outbound engine pass now: enroll and send due playbook steps")
    sub.add_parser("bounce-intake", help="read bounces and spam reports from the outreach mailboxes (IMAP)")
    sub.add_parser("email-test-report", help="the English-market email test: health, sends, claims and payments")
    free_chat = sub.add_parser("enable-free-chat", help="switch the website assistant on for claimed sites that never "
                                                        "touched it (needs FREE_AI_HELPER_ENABLED)")
    free_chat.add_argument("--limit", type=int, default=500)
    sub.add_parser("abroad-records", help="list the bookings and phone numbers of businesses abroad saved the "
                                          "Philippine way (docs/ABROAD_RECORDS.md); reads only")
    sub.add_parser("chat-digest", help="send the weekly assistant summaries that are due")
    mail = sub.add_parser("mail-bootstrap", help="first-run setup of a fresh Stalwart mail server")
    mail.add_argument("--hostname", required=True, help="the mail server's public name, e.g. mail.gumanext.dev")
    mail.add_argument("--domain", required=True, help="the platform's own mail domain, e.g. gumanext.dev")
    enqueue = sub.add_parser("enqueue")
    enqueue.add_argument("--limit", type=int, default=1000)
    enqueue.add_argument("--publish", action="store_true", help="put the sites live without a claim")
    suppress = sub.add_parser("suppress", help="manage the do-not-contact list (email or whole domain)")
    suppress.add_argument("action", choices=["add", "remove", "list", "check"])
    suppress.add_argument("value", nargs="?", help="email address, or a domain with --domain")
    suppress.add_argument("--domain", action="store_true", help="VALUE is a whole domain")
    suppress.add_argument("--reason", default=SuppressionReason.REQUESTED.value,
                          choices=[r.value for r in SuppressionReason])
    suppress.add_argument("--note")
    worker = sub.add_parser("worker")
    worker.add_argument("--once", action="store_true", help="drain due jobs, relay events, then exit")
    args = parser.parse_args(argv)
    if args.command == "suppress" and args.action != "list" and not args.value:
        parser.error(f"suppress {args.action} needs a VALUE")

    if args.command == "worker":
        factory_worker = FactoryWorker(SessionLocal, settings)
        if not args.once:
            factory_worker.run_forever()
            return 0
        result: object = {"jobs": factory_worker.drain(), "events_relayed": factory_worker.relay_events(),
                          "automations": factory_worker.automation_tick()}
    elif args.command == "enqueue":
        with SessionLocal() as db:
            result = WebsiteService(db, settings).enqueue_batch(
                GenerateBatchRequest(limit=args.limit, publish=args.publish)).model_dump()
    elif args.command == "mail-bootstrap":
        import os

        from app.services.mail_provider import bootstrap_stalwart

        user, _, secret = os.environ.get("STALWART_RECOVERY_ADMIN", "").partition(":")
        if not secret:
            print("Set STALWART_RECOVERY_ADMIN=admin:<password> (the same value given to the Stalwart container)")
            return 2
        created = bootstrap_stalwart(settings.stalwart_url, user, secret, hostname=args.hostname,
                                     default_domain=args.domain)
        result = {**created, "next": "Set STALWART_USERNAME/STALWART_SECRET to these values, MAIL_PROVIDER=stalwart, "
                                     "restart Stalwart, and remove STALWART_RECOVERY_ADMIN."}
    elif args.command == "photo-library":
        with SessionLocal() as db:
            result = AssetService(db, settings).build_photo_library(args.industry, redo_rejected=args.redo_rejected)
    elif args.command == "generate":
        result = cmd_generate(args.limit, args.publish)
    else:
        with SessionLocal() as db:
            if args.command == "seed":
                result = seed_all(db, settings, demo=args.demo)
            elif args.command == "taxonomy-seed":
                from app.services.taxonomy_service import TaxonomyService

                result = TaxonomyService(db, settings).seed()
            elif args.command == "taxonomy-eval":
                from app.domains.taxonomy.evaluate import evaluate, load_examples
                from app.services.taxonomy_service import TaxonomyService

                result = evaluate(TaxonomyService(db, settings).engine(use_ai=False), load_examples())
            elif args.command in ("taxonomy-import-codes", "taxonomy-import-mappings"):
                from datetime import date
                from pathlib import Path

                from app.services.taxonomy_codes import import_codes, import_mappings

                if args.command == "taxonomy-import-codes":
                    report = import_codes(db, system=args.system, revision=args.revision, path=Path(args.file),
                                          source=args.source, actor=SYSTEM, dry_run=args.dry_run,
                                          effective_from=date.fromisoformat(args.effective_from)
                                          if args.effective_from else None)
                else:
                    report = import_mappings(db, path=Path(args.file), actor=SYSTEM, dry_run=args.dry_run)
                result = vars(report)
                if report.errors:
                    print(json.dumps(result, default=str))
                    return 1
            elif args.command == "sync-templates":
                result = TemplateService(db, settings).sync_from_disk(SYSTEM).model_dump()
            elif args.command == "rescore-leads":
                result = {"rescored": CrmService(db, settings).rescore_all()}
            elif args.command == "suppress":
                result = cmd_suppress(db, args)
            elif args.command == "backfill-prospects":
                result = vars(ProspectService(db).backfill())
            elif args.command == "rescore-prospects":
                result = {"rescored": ProspectService(db).rescore_all()}
            elif args.command == "outbound-tick":
                from app.services.outbound_engine import OutboundEngine

                result = OutboundEngine(db, settings).tick()
            elif args.command == "bounce-intake":
                from app.services.bounce_intake import BounceIntake

                result = BounceIntake(db, settings).run()
            elif args.command == "email-test-report":
                from app.services.email_test import EmailTest

                result = EmailTest(db, settings).report()
            elif args.command == "enable-free-chat":
                result = cmd_enable_free_chat(db, settings, args.limit)
            elif args.command == "abroad-records":
                from app.services.abroad_check import check

                result = check(db, settings)
            elif args.command == "chat-digest":
                from app.services.chat_notifications import ChatNotifier

                result = ChatNotifier(db, settings).weekly()
                db.commit()
            elif args.command == "create-admin":
                user = AuthService(db).ensure_admin(args.email, args.password)
                result = {"admin": user.email}
            else:
                result = OutreachService(db, settings).dispatch_due().model_dump()
    print(json.dumps(result, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
