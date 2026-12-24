from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    analytics,
    auth,
    automation,
    billing,
    businesses,
    claims,
    compliance,
    customer,
    discovery,
    domains,
    engagement,
    health,
    outreach,
    pipeline,
    presence,
    public,
    taxonomy,
    team,
    templates,
    vendor_check,
    websites,
)

api_router = APIRouter()
for module in (auth, businesses, templates, websites, claims, customer, engagement, outreach, billing, analytics, admin,
               public, health):
    api_router.include_router(module.router)
api_router.include_router(automation.router)
api_router.include_router(automation.gateway)
api_router.include_router(presence.router)
api_router.include_router(discovery.router)
api_router.include_router(compliance.router)
api_router.include_router(vendor_check.router)
api_router.include_router(pipeline.router)
api_router.include_router(domains.router)
api_router.include_router(domains.edge)
api_router.include_router(team.router)
api_router.include_router(team.invitations)
for taxonomy_router in (taxonomy.router, taxonomy.customer_router, taxonomy.staff_router, taxonomy.admin_router):
    api_router.include_router(taxonomy_router)
