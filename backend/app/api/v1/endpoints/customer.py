"""Customer portal API (12-customer-portal)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile, status
from sqlalchemy import select

from app.api.deps import AppSettings, CustomerUser, DbSession, actor_for, human_only
from app.core.exceptions import NotFoundError, ServiceUnavailableError
from app.domains.billing.entitlements import Feature
from app.domains.billing.enums import PaymentStatus
from app.models import MediaAsset, Payment, Subscription
from app.schemas.customer import (
    BillingRead,
    ChangePlanRequest,
    CustomerDashboard,
    CustomerProfileUpdate,
    LeadRead,
    MediaRead,
    PaymentRead,
    PlanRead,
    SubscriptionRead,
)
from app.schemas.website import ContentBlockRead, ContentUpdate
from app.services.asset_service import AssetService
from app.services.customer_service import BillingService, CustomerService
from app.services.entitlements import require_feature
from app.services.message_service import MessageService
from app.services.payment_gateways import PaymentGatewayError
from app.services.pricing_service import PricingService
from app.services.providers import providers
from app.services.website_service import WebsiteService

router = APIRouter(prefix="/customer", tags=["Customer Portal"])


@router.get("/dashboard", response_model=CustomerDashboard)
def dashboard(user: CustomerUser, db: DbSession, settings: AppSettings) -> CustomerDashboard:
    service = CustomerService(db, settings)
    return service.dashboard(service.for_member(user))


@router.get("/content", response_model=list[ContentBlockRead])
def get_content(user: CustomerUser, db: DbSession, settings: AppSettings) -> list:
    service = CustomerService(db, settings)
    return service.website(service.for_user(user)).contents


@router.put("/content", response_model=list[ContentBlockRead], summary="Update a content section")
def update_content(body: ContentUpdate, request: Request, user: CustomerUser, db: DbSession,
                   settings: AppSettings) -> list:
    service = CustomerService(db, settings)
    website = service.website(service.for_user(user))
    WebsiteService(db, settings).update_content(website, body.section_key, body.updates,
                                                actor_for(request, user), service.content_source(),
                                                body.republish)
    return website.contents


@router.put("/profile", response_model=CustomerDashboard, summary="Update business profile details")
def update_profile(body: CustomerProfileUpdate, request: Request, user: CustomerUser, db: DbSession,
                   settings: AppSettings) -> CustomerDashboard:
    service = CustomerService(db, settings)
    customer = service.update_profile(service.for_user(user), body, actor_for(request, user))
    return service.dashboard(customer)


@router.get("/leads", response_model=list[LeadRead], summary="Messages from the website's contact form (every plan)")
def leads(user: CustomerUser, db: DbSession, settings: AppSettings) -> list[LeadRead]:
    customer = CustomerService(db, settings).for_member(user)
    require_feature(db, customer.business_id, Feature.CONTACT_FORM)
    return MessageService(db, settings).recent(customer.business_id)


@router.post("/leads/{lead_id}/done", status_code=status.HTTP_204_NO_CONTENT,
             summary="This message has been dealt with: stop listing it as waiting")
def lead_done(lead_id: uuid.UUID, user: CustomerUser, db: DbSession, settings: AppSettings) -> None:
    customer = CustomerService(db, settings).for_member(user)
    require_feature(db, customer.business_id, Feature.CONTACT_FORM)
    MessageService(db, settings).done(customer.business_id, lead_id, user.id)


@router.get("/plans", response_model=list[PlanRead], summary="Plans at the prices this customer pays")
def plans(user: CustomerUser, db: DbSession, settings: AppSettings) -> list[PlanRead]:
    pricing, customer = PricingService(db), CustomerService(db, settings).for_user(user)
    return pricing.catalog(pricing.for_customer(customer), keeping=customer.plan)


@router.get("/subscription", response_model=SubscriptionRead)
def subscription(user: CustomerUser, db: DbSession, settings: AppSettings) -> Subscription:
    customer = CustomerService(db, settings).for_user(user)
    return BillingService(db, settings).current(customer)


@router.post("/subscription", response_model=SubscriptionRead, summary="Change plan",
             dependencies=[Depends(human_only)])
def change_plan(body: ChangePlanRequest, request: Request, user: CustomerUser, db: DbSession,
                settings: AppSettings) -> Subscription:
    customer = CustomerService(db, settings).for_user(user)
    return BillingService(db, settings).change_plan(customer, body.plan, actor_for(request, user))


@router.get("/billing", response_model=BillingRead, summary="Plan in force, what is waiting to be paid, and receipts")
def billing(user: CustomerUser, db: DbSession, settings: AppSettings) -> BillingRead:
    customer = CustomerService(db, settings).for_user(user)
    service = BillingService(db, settings)
    paid = db.scalars(select(Payment).where(Payment.customer_id == customer.id, Payment.status == PaymentStatus.PAID)
                      .order_by(Payment.paid_at.desc()).limit(24)).all()
    return BillingRead(online_payment=service.gateway is not None, subscription=service.current(customer),
                       pending_payment=service.pending_payment(customer), payments=list(paid))


@router.post("/billing/checkout", response_model=PaymentRead, status_code=status.HTTP_201_CREATED,
             summary="Open a checkout for one period of a plan", dependencies=[Depends(human_only)])
def checkout(body: ChangePlanRequest, request: Request, user: CustomerUser, db: DbSession,
             settings: AppSettings) -> Payment:
    customer = CustomerService(db, settings).for_user(user)
    try:
        return BillingService(db, settings).start_checkout(customer, body.plan, actor_for(request, user))
    except PaymentGatewayError as exc:
        raise ServiceUnavailableError("The payment page could not be opened. Please try again in a moment.") from exc


@router.post("/billing/payments/{payment_id}/confirm", response_model=PaymentRead,
             summary="Back from the checkout: check whether the payment went through")
def confirm_payment(payment_id: uuid.UUID, user: CustomerUser, db: DbSession, settings: AppSettings) -> Payment:
    customer = CustomerService(db, settings).for_user(user)
    try:
        return BillingService(db, settings).confirm(customer, payment_id)
    except PaymentGatewayError as exc:
        raise ServiceUnavailableError("We could not reach the payment provider. Your payment is safe; "
                                      "it will show here shortly.") from exc


# --- Media library (12-customer-portal) ------------------------------------------------------
@router.get("/media", response_model=list[MediaRead], summary="Uploaded images")
def list_media(user: CustomerUser, db: DbSession, settings: AppSettings) -> list[MediaAsset]:
    customer = CustomerService(db, settings).for_user(user)
    return list(AssetService(db, settings).uploads(customer.business))


@router.post("/media", response_model=MediaRead, status_code=status.HTTP_201_CREATED,
             summary="Upload a JPEG/PNG/WebP image (use it in the gallery or as the hero image)")
async def upload_media(user: CustomerUser, db: DbSession, settings: AppSettings, file: UploadFile = File(...),
                       alt_text: str | None = Form(None, max_length=255)) -> MediaAsset:
    customer = CustomerService(db, settings).for_user(user)
    data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    return AssetService(db, settings).upload(customer.business, data, alt_text)


@router.get("/media/{asset_id}/file", summary="Image bytes (for previews in the portal)")
def media_file(asset_id: uuid.UUID, user: CustomerUser, db: DbSession, settings: AppSettings) -> Response:
    customer = CustomerService(db, settings).for_user(user)
    asset = db.get(MediaAsset, asset_id)
    if asset is None or asset.business_id not in (None, customer.business_id):
        raise NotFoundError("Image not found")
    return Response(providers.storage.get_object(asset.storage_key), media_type=asset.mime_type,
                    headers={"Cache-Control": "private, max-age=3600", "Content-Security-Policy": "default-src 'none'"})


@router.delete("/media/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_media(asset_id: uuid.UUID, request: Request, user: CustomerUser, db: DbSession,
                 settings: AppSettings) -> None:
    service = CustomerService(db, settings)
    customer = service.for_user(user)
    service.remove_image_references(customer, str(asset_id), actor_for(request, user))
    AssetService(db, settings).delete_upload(customer.business, asset_id)
    db.commit()
