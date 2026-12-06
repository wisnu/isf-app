from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.generalaffair.external_relations import service
from app.modules.generalaffair.external_relations.schema import (
    ContactBody,
    ExternalOrgBody,
    RegionAreaBody,
)
from app.modules.generalaffair.external_relations.service import (
    ISLAMIC_ORG,
    NEWS_AGENCY,
    ExternalRelationsError,
)
from app.shared.db import ping
from app.shared.errors import safe_error
from app.shared.response import err, ok

router = APIRouter(
    prefix="/generalaffair/external-relations",
    tags=["generalaffair-external-relations"],
)


def _unavailable() -> JSONResponse:
    return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))


def _error_response(e: ExternalRelationsError) -> JSONResponse:
    return JSONResponse(status_code=e.status, content=err(e.code, e.message))


# ── Regions & Representatives ─────────────────────────────────────────────────


@router.get("/regions")
async def list_regions_endpoint(
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if not await ping():
        return _unavailable()
    result = await service.list_regions(search=search, page=page, page_size=page_size)
    return ok(result.model_dump())


@router.get("/regions/{region_id}")
async def get_region_endpoint(region_id: int):
    if not await ping():
        return _unavailable()
    try:
        detail = await service.get_region_detail(region_id)
        return ok(detail.model_dump())
    except ExternalRelationsError as e:
        return _error_response(e)


@router.post("/regions", status_code=201)
async def create_region_endpoint(body: RegionAreaBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.create_region(body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.put("/regions/{region_id}")
async def update_region_endpoint(region_id: int, body: RegionAreaBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.update_region(region_id, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.delete("/regions/{region_id}")
async def delete_region_endpoint(region_id: int):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.delete_region(region_id))
    except ExternalRelationsError as e:
        return _error_response(e)
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.get("/regions/{region_id}/representatives")
async def list_representatives_endpoint(
    region_id: int,
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if not await ping():
        return _unavailable()
    try:
        result = await service.list_representatives(
            region_id, search=search, page=page, page_size=page_size
        )
        return ok(result.model_dump())
    except ExternalRelationsError as e:
        return _error_response(e)


@router.post("/regions/{region_id}/representatives", status_code=201)
async def create_representative_endpoint(region_id: int, body: ContactBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.create_representative(region_id, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.put("/regions/{region_id}/representatives/{rep_id}")
async def update_representative_endpoint(region_id: int, rep_id: int, body: ContactBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.update_representative(region_id, rep_id, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.delete("/regions/{region_id}/representatives/{rep_id}")
async def delete_representative_endpoint(region_id: int, rep_id: int):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.delete_representative(region_id, rep_id))
    except ExternalRelationsError as e:
        return _error_response(e)
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


# ── Islamic Organizations & Contacts ──────────────────────────────────────────


@router.get("/islamic-organizations")
async def list_islamic_orgs_endpoint(
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if not await ping():
        return _unavailable()
    result = await service.list_external_orgs(
        ISLAMIC_ORG, search=search, page=page, page_size=page_size
    )
    return ok(result.model_dump())


@router.get("/islamic-organizations/{org_id}")
async def get_islamic_org_endpoint(org_id: int):
    if not await ping():
        return _unavailable()
    try:
        detail = await service.get_external_org_detail(ISLAMIC_ORG, org_id)
        return ok(detail.model_dump())
    except ExternalRelationsError as e:
        return _error_response(e)


@router.post("/islamic-organizations", status_code=201)
async def create_islamic_org_endpoint(body: ExternalOrgBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.create_external_org(ISLAMIC_ORG, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.put("/islamic-organizations/{org_id}")
async def update_islamic_org_endpoint(org_id: int, body: ExternalOrgBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.update_external_org(ISLAMIC_ORG, org_id, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.delete("/islamic-organizations/{org_id}")
async def delete_islamic_org_endpoint(org_id: int):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.delete_external_org(ISLAMIC_ORG, org_id))
    except ExternalRelationsError as e:
        return _error_response(e)
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.get("/islamic-organizations/{org_id}/contacts")
async def list_islamic_org_contacts_endpoint(
    org_id: int,
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if not await ping():
        return _unavailable()
    try:
        result = await service.list_external_contacts(
            ISLAMIC_ORG, org_id, search=search, page=page, page_size=page_size
        )
        return ok(result.model_dump())
    except ExternalRelationsError as e:
        return _error_response(e)


@router.post("/islamic-organizations/{org_id}/contacts", status_code=201)
async def create_islamic_org_contact_endpoint(org_id: int, body: ContactBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.create_external_contact(ISLAMIC_ORG, org_id, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.put("/islamic-organizations/{org_id}/contacts/{contact_id}")
async def update_islamic_org_contact_endpoint(org_id: int, contact_id: int, body: ContactBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.update_external_contact(ISLAMIC_ORG, org_id, contact_id, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.delete("/islamic-organizations/{org_id}/contacts/{contact_id}")
async def delete_islamic_org_contact_endpoint(org_id: int, contact_id: int):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.delete_external_contact(ISLAMIC_ORG, org_id, contact_id))
    except ExternalRelationsError as e:
        return _error_response(e)
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


# ── News Agencies & Journalists ───────────────────────────────────────────────


@router.get("/news-agencies")
async def list_news_agencies_endpoint(
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if not await ping():
        return _unavailable()
    result = await service.list_external_orgs(
        NEWS_AGENCY, search=search, page=page, page_size=page_size
    )
    return ok(result.model_dump())


@router.get("/news-agencies/{agency_id}")
async def get_news_agency_endpoint(agency_id: int):
    if not await ping():
        return _unavailable()
    try:
        detail = await service.get_external_org_detail(NEWS_AGENCY, agency_id)
        return ok(detail.model_dump())
    except ExternalRelationsError as e:
        return _error_response(e)


@router.post("/news-agencies", status_code=201)
async def create_news_agency_endpoint(body: ExternalOrgBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.create_external_org(NEWS_AGENCY, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.put("/news-agencies/{agency_id}")
async def update_news_agency_endpoint(agency_id: int, body: ExternalOrgBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.update_external_org(NEWS_AGENCY, agency_id, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.delete("/news-agencies/{agency_id}")
async def delete_news_agency_endpoint(agency_id: int):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.delete_external_org(NEWS_AGENCY, agency_id))
    except ExternalRelationsError as e:
        return _error_response(e)
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.get("/news-agencies/{agency_id}/journalists")
async def list_journalists_endpoint(
    agency_id: int,
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    if not await ping():
        return _unavailable()
    try:
        result = await service.list_external_contacts(
            NEWS_AGENCY, agency_id, search=search, page=page, page_size=page_size
        )
        return ok(result.model_dump())
    except ExternalRelationsError as e:
        return _error_response(e)


@router.post("/news-agencies/{agency_id}/journalists", status_code=201)
async def create_journalist_endpoint(agency_id: int, body: ContactBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.create_external_contact(NEWS_AGENCY, agency_id, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.put("/news-agencies/{agency_id}/journalists/{contact_id}")
async def update_journalist_endpoint(agency_id: int, contact_id: int, body: ContactBody):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.update_external_contact(NEWS_AGENCY, agency_id, contact_id, body))
    except ExternalRelationsError as e:
        return _error_response(e)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.delete("/news-agencies/{agency_id}/journalists/{contact_id}")
async def delete_journalist_endpoint(agency_id: int, contact_id: int):
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.delete_external_contact(NEWS_AGENCY, agency_id, contact_id))
    except ExternalRelationsError as e:
        return _error_response(e)
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))
