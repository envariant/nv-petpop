"""The /api/v1 surface, built once and bound to an implementation (BRIEF Sections 9 and 17).

mock-server/ and backend/api/ both call `make_app(impl)`, so their OpenAPI documents are identical by
construction and data/schema/openapi.json is the single contract. The contract test then checks that each
implementation's responses actually conform to it.

Three routers: meta (health, signed files, the public result page), /kiosk (anonymous kiosk session: the library
release, compositions and their Stage-F-only export, the five-tap ops panel behind the kiosk's staff PIN) and
/studio (staff login; roles operator < curator < admin: operators run jobs and batches, curators review, edit and
publish library items, admins pack releases).
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from fastapi import APIRouter, Depends, FastAPI, File, Header, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, Response

from . import models as m
from petpop_core.schemas import load_schema

API_PREFIX = "/api/v1"
KIOSK = f"{API_PREFIX}/kiosk"
STUDIO = f"{API_PREFIX}/studio"
ACCOUNT = f"{API_PREFIX}/account"
ROLE_RANK = {"operator": 1, "curator": 2, "admin": 3}
MANUAL_MAX_BYTES = 150 * 2**20  # a textured GLB from the vendor's app
STAFF_TOKEN_TTL_S = 12 * 3600


class ApiError(Exception):
    def __init__(self, status: int, detail: Any) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


class ApiImpl(Protocol):
    mode: str
    server: str
    staff_token: str  # the kiosk's local ops PIN
    secret: str

    # studio auth: the role of a valid username/password, else None
    def authenticate(self, username: str, password: str) -> str | None: ...

    # kiosk
    async def create_session(self, body: m.SessionCreate) -> m.Session: ...
    async def breeds(self, species: str, q: str | None) -> m.BreedList: ...
    async def kiosk_ops(self) -> m.KioskOps: ...
    async def kiosk_reprint(self, composition_id: str) -> m.KioskOrder: ...
    async def kiosk_order_ready(self, composition_id: str) -> m.KioskOrder: ...
    # kiosk library mode (BRIEF Section 16)
    async def library_release(self, species: str) -> m.LibraryRelease: ...
    async def library_families(self, species: str) -> m.LibraryFamilies: ...
    async def library_parts(self, species: str, region: str | None) -> m.LibraryParts: ...
    async def library_patterns(self, species: str) -> m.LibraryPatterns: ...
    async def library_file(self, species: str, path: str) -> Response: ...
    async def create_composition(self, body: m.CompositionCreate, base: str) -> m.CompositionStatus: ...
    async def quote_composition(self, body: m.QuoteRequest) -> m.Quote: ...
    async def get_composition(self, composition_id: str, base: str) -> m.CompositionStatus: ...
    async def export_composition(self, composition_id: str, body: m.OrderRequest, account_token: str | None) -> m.ExportAccepted: ...
    # customer accounts (decision 126): the shared Accounts service, and the account's orders
    accounts: Any
    async def account_orders(self, account_token: str | None) -> m.AccountOrders: ...
    async def bespoke(self, composition_id: str, body: m.BespokeRequest) -> m.BespokeAccepted: ...
    # payment for an order (decision 125)
    async def create_payment(self, composition_id: str, body: m.PaymentCreate) -> m.Payment: ...
    async def get_payment(self, composition_id: str) -> m.Payment: ...
    async def simulate_payment(self, composition_id: str) -> m.Payment: ...
    # studio
    async def parse(self, req: m.ParseRequest) -> m.ParseResponse: ...
    async def create_job(self, body: m.JobCreate, user: m.StaffUser) -> m.JobCreated: ...
    async def get_job(self, job_id: str, base: str) -> m.Job: ...
    def job_events(self, job_id: str, base: str) -> AsyncIterator[m.ProgressEvent]: ...
    async def tweak(self, job_id: str, req: m.TweakRequest, user: m.StaffUser) -> m.JobCreated: ...
    async def fulfil(self, job_id: str) -> m.FulfilResponse: ...
    async def staff_queue(self, base: str) -> m.StaffQueue: ...
    async def staff_retry(self, job_id: str, user: m.StaffUser) -> m.JobCreated: ...
    # per-job GenAI profiles (decision 113)
    async def genai_profiles(self) -> m.GenaiProfiles: ...
    # manual mode (decision 111): provider requests the operator runs in the vendor's app
    async def manual_tasks(self, status: str, base: str) -> m.ManualTaskList: ...
    async def manual_task(self, task_id: str, base: str) -> m.ManualTask: ...
    async def submit_manual(self, task_id: str, filename: str, data: bytes, user: m.StaffUser, base: str,
                            slot: str | None = None) -> m.ManualTask: ...
    # the part library (decision 127): the shared PartLibrary service
    parts: Any
    # studio library (M8): batches, review, editors, publish, releases
    async def create_batch(self, body: m.BatchCreate, user: m.StaffUser) -> m.Batch: ...
    async def list_batches(self) -> m.BatchList: ...
    async def get_batch(self, batch_id: str) -> m.Batch: ...
    async def review_batch(self, batch_id: str, body: m.ReviewRequest, user: m.StaffUser) -> m.Batch: ...
    async def library_items(self, species: str, kind: str | None, status: str | None) -> m.LibraryItemList: ...
    async def edit_item(self, species: str, kind: str, item_id: str, patch: m.LibraryItemPatch) -> m.LibraryItem: ...
    async def publish_item(self, species: str, kind: str, item_id: str, user: m.StaffUser) -> m.LibraryItem: ...
    async def unpublish_item(self, species: str, kind: str, item_id: str) -> m.LibraryItem: ...
    async def create_release(self, body: m.ReleaseCreate, user: m.StaffUser) -> m.ReleaseInfo: ...
    async def list_releases(self) -> m.ReleaseList: ...
    # meta
    async def result(self, token: str, base: str) -> m.ResultPage: ...
    async def file(self, key: str, exp: int, sig: str) -> Response: ...


# --------------------------------------------------------------------------- signing

def sign(secret: str, key: str, exp: int) -> str:
    return hmac.new(secret.encode(), f"{key}|{exp}".encode(), hashlib.sha256).hexdigest()[:32]


def signed_file_url(secret: str, key: str, ttl_s: int = 7 * 24 * 3600, base: str = "") -> str:
    exp = int(time.time()) + ttl_s
    return f"{base}{API_PREFIX}/files/{key}?exp={exp}&sig={sign(secret, key, exp)}"


def check_sig(secret: str, key: str, exp: int, sig: str) -> bool:
    return exp >= int(time.time()) and hmac.compare_digest(sign(secret, key, exp), sig)


def make_token(secret: str, job_id: str, ttl_s: int = 7 * 24 * 3600) -> str:
    exp = int(time.time()) + ttl_s
    return f"{job_id}.{exp}.{sign(secret, 'result:' + job_id, exp)}"


def read_token(secret: str, token: str) -> tuple[str, int]:
    try:
        job_id, exp_s, sig = token.rsplit(".", 2)
        exp = int(exp_s)
    except ValueError as exc:
        raise ApiError(404, "unknown result") from exc
    if not check_sig(secret, "result:" + job_id, exp, sig):
        raise ApiError(410, "result link expired or invalid")
    return job_id, exp


def make_staff_token(secret: str, username: str, role: str, ttl_s: int = STAFF_TOKEN_TTL_S) -> m.StaffToken:
    exp = int(time.time()) + ttl_s
    token = f"{username}.{role}.{exp}.{sign(secret, f'staff:{username}:{role}', exp)}"
    return m.StaffToken(token=token, user=m.StaffUser(username=username, role=role),
                        expires_at=datetime.fromtimestamp(exp, UTC))


def read_staff_token(secret: str, token: str | None) -> m.StaffUser:
    try:
        username, role, exp_s, sig = (token or "").rsplit(".", 3)
        exp = int(exp_s)
    except ValueError as exc:
        raise ApiError(401, "staff login required") from exc
    if role not in ROLE_RANK or not check_sig(secret, f"staff:{username}:{role}", exp, sig):
        raise ApiError(401, "staff login required")
    return m.StaffUser(username=username, role=role)


# --------------------------------------------------------------------------- router

ERR = {404: {"model": m.ErrorBody}, 409: {"model": m.ErrorBody}, 422: {"model": m.ErrorBody}}
AUTH = {401: {"model": m.ErrorBody}, 403: {"model": m.ErrorBody}}


def _base(request: Request) -> str:
    return str(request.base_url).rstrip("/")


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def make_routers(impl: ApiImpl) -> list[APIRouter]:
    meta = APIRouter(prefix=API_PREFIX)
    kiosk = APIRouter(prefix=KIOSK, tags=["kiosk"])
    studio = APIRouter(prefix=STUDIO, tags=["studio"])

    def staff(min_role: str = "operator"):
        def dep(authorization: str | None = Header(None)) -> m.StaffUser:
            user = read_staff_token(impl.secret, _bearer(authorization))
            if ROLE_RANK[user.role] < ROLE_RANK[min_role]:
                raise ApiError(403, f"needs the {min_role} role")
            return user
        return dep

    operator = Depends(staff("operator"))
    curator = Depends(staff("curator"))
    admin = Depends(staff("admin"))

    # ------------------------------------------------------------------ meta
    @meta.get("/health", response_model=m.Health, tags=["meta"], operation_id="health")
    async def health() -> m.Health:
        return m.Health(status="ok", mode=impl.mode, api_version=m.API_VERSION, server=impl.server)

    @meta.get("/r/{token}", response_model=m.ResultPage, tags=["public"], operation_id="getResult",
              responses={404: {"model": m.ErrorBody}, 410: {"model": m.ErrorBody}})
    async def result(token: str, request: Request) -> m.ResultPage:
        return await impl.result(token, _base(request))

    @meta.get("/files/{key:path}", tags=["public"], operation_id="getFile",
              responses={200: {"content": {"application/octet-stream": {}}, "description": "Artefact bytes"},
                         403: {"model": m.ErrorBody}, 404: {"model": m.ErrorBody}})
    async def file(key: str, exp: int = Query(...), sig: str = Query(...)) -> Response:
        return await impl.file(key, exp, sig)

    # ------------------------------------------------------------------ kiosk (anonymous session)
    @kiosk.post("/sessions", response_model=m.Session, status_code=201, operation_id="kioskCreateSession")
    async def create_session(body: m.SessionCreate) -> m.Session:
        return await impl.create_session(body)

    @kiosk.get("/breeds", response_model=m.BreedList, operation_id="kioskListBreeds", responses=ERR)
    async def kiosk_breeds(species: m.Species = Query(...), q: str | None = Query(None, max_length=40)) -> m.BreedList:
        return await impl.breeds(species, q)

    # library mode: the active release (read-only) and compositions, the order record
    @kiosk.get("/library/{species}", response_model=m.LibraryRelease, operation_id="kioskLibraryRelease", responses=ERR)
    async def library_release(species: m.Species) -> m.LibraryRelease:
        return await impl.library_release(species)

    @kiosk.get("/library/{species}/families", response_model=m.LibraryFamilies, operation_id="kioskLibraryFamilies", responses=ERR)
    async def library_families(species: m.Species) -> m.LibraryFamilies:
        return await impl.library_families(species)

    @kiosk.get("/library/{species}/parts", response_model=m.LibraryParts, operation_id="kioskLibraryParts", responses=ERR)
    async def library_parts(species: m.Species, region: m.Region | Literal["shells"] | None = Query(None)) -> m.LibraryParts:
        return await impl.library_parts(species, region)

    @kiosk.get("/library/{species}/patterns", response_model=m.LibraryPatterns, operation_id="kioskLibraryPatterns", responses=ERR)
    async def library_patterns(species: m.Species) -> m.LibraryPatterns:
        return await impl.library_patterns(species)

    @kiosk.get("/library/{species}/files/{path:path}", operation_id="kioskLibraryFile",
               responses={200: {"content": {"application/octet-stream": {}}, "description": "A file of the active release"},
                          404: {"model": m.ErrorBody}})
    async def library_file(species: m.Species, path: str) -> Response:
        return await impl.library_file(species, path)

    @kiosk.post("/quote", response_model=m.Quote, operation_id="kioskQuote", responses=ERR)
    async def quote_composition(body: m.QuoteRequest) -> m.Quote:
        """What a design costs as it stands, line by line (decision 137): nothing is saved."""
        return await impl.quote_composition(body)

    @kiosk.post("/compositions", response_model=m.CompositionStatus, status_code=201, operation_id="kioskCreateComposition",
                responses=ERR)
    async def create_composition(body: m.CompositionCreate, request: Request) -> m.CompositionStatus:
        return await impl.create_composition(body, _base(request))

    @kiosk.get("/compositions/{composition_id}", response_model=m.CompositionStatus, operation_id="kioskGetComposition",
               responses=ERR)
    async def get_composition(composition_id: str, request: Request) -> m.CompositionStatus:
        return await impl.get_composition(composition_id, _base(request))

    @kiosk.post("/compositions/{composition_id}/export", response_model=m.ExportAccepted, status_code=202,
                operation_id="kioskExportComposition", responses=ERR)
    async def export_composition(composition_id: str, body: m.OrderRequest | None = None,
                                 authorization: str | None = Header(None)) -> m.ExportAccepted:
        """Place the order: the ticket, and Stage F on the kiosk queue (idempotent). A guest gives a contact (email or
        phone) for the "it is ready" message; a signed-in account (bearer token) may use its own."""
        return await impl.export_composition(composition_id, body or m.OrderRequest(), _bearer(authorization))

    @kiosk.post("/compositions/{composition_id}/bespoke", response_model=m.BespokeAccepted, status_code=201,
                operation_id="kioskBespoke", responses={**ERR, 403: {"model": m.ErrorBody}})
    async def bespoke(composition_id: str, body: m.BespokeRequest) -> m.BespokeAccepted:
        return await impl.bespoke(composition_id, body)

    @kiosk.post("/compositions/{composition_id}/payment", response_model=m.Payment, status_code=201,
                operation_id="kioskCreatePayment", responses={**ERR, 409: {"model": m.ErrorBody}, 502: {"model": m.ErrorBody}})
    async def create_payment(composition_id: str, body: m.PaymentCreate) -> m.Payment:
        """Start paying for an ordered composition (its export requested). A new call replaces a pending payment
        (another method, or an expired QR); a paid order answers 409."""
        return await impl.create_payment(composition_id, body)

    @kiosk.get("/compositions/{composition_id}/payment", response_model=m.Payment, operation_id="kioskGetPayment",
               responses=ERR)
    async def get_payment(composition_id: str) -> m.Payment:
        """The order's latest payment, its status refreshed from the provider while pending."""
        return await impl.get_payment(composition_id)

    @kiosk.post("/compositions/{composition_id}/payment/simulate", response_model=m.Payment, operation_id="kioskSimulatePayment",
                responses={**ERR, 403: {"model": m.ErrorBody}})
    async def simulate_payment(composition_id: str) -> m.Payment:
        """The fake provider only (tests, demos): mark the pending payment paid. 403 with a real provider."""
        return await impl.simulate_payment(composition_id)

    @kiosk.get("/ops", response_model=m.KioskOps, operation_id="kioskOps", responses={403: {"model": m.ErrorBody}})
    async def kiosk_ops(x_staff_token: str | None = Header(None)) -> m.KioskOps:
        if not x_staff_token or not hmac.compare_digest(x_staff_token, impl.staff_token):
            raise ApiError(403, "staff PIN required")
        return await impl.kiosk_ops()

    @kiosk.post("/ops/orders/{composition_id}/reprint", response_model=m.KioskOrder, operation_id="kioskReprint",
                responses={**ERR, 403: {"model": m.ErrorBody}})
    async def kiosk_reprint(composition_id: str, x_staff_token: str | None = Header(None)) -> m.KioskOrder:
        if not x_staff_token or not hmac.compare_digest(x_staff_token, impl.staff_token):
            raise ApiError(403, "staff PIN required")
        return await impl.kiosk_reprint(composition_id)

    @kiosk.post("/ops/orders/{composition_id}/ready", response_model=m.KioskOrder, operation_id="kioskOrderReady",
                responses={**ERR, 403: {"model": m.ErrorBody}})
    async def kiosk_order_ready(composition_id: str, x_staff_token: str | None = Header(None)) -> m.KioskOrder:
        """Staff: the figurine is printed and ready to collect; the customer is told (push, email or SMS)."""
        if not x_staff_token or not hmac.compare_digest(x_staff_token, impl.staff_token):
            raise ApiError(403, "staff PIN required")
        return await impl.kiosk_order_ready(composition_id)

    # ------------------------------------------------------------------ studio (staff login)
    @studio.post("/auth/login", response_model=m.StaffToken, operation_id="studioLogin", responses=AUTH)
    async def login(body: m.StaffLogin) -> m.StaffToken:
        role = impl.authenticate(body.username, body.password)
        if not role:
            raise ApiError(401, "wrong username or password")
        return make_staff_token(impl.secret, body.username, role)

    @studio.get("/auth/me", response_model=m.StaffUser, operation_id="studioMe", responses=AUTH)
    async def me(user: m.StaffUser = operator) -> m.StaffUser:
        return user

    @studio.get("/breeds", response_model=m.BreedList, operation_id="studioListBreeds", responses={**ERR, **AUTH})
    async def studio_breeds(species: m.Species = Query(...), q: str | None = Query(None, max_length=40),
                            _: m.StaffUser = operator) -> m.BreedList:
        return await impl.breeds(species, q)

    @studio.post("/spec/parse", response_model=m.ParseResponse, operation_id="studioParseSpec", responses={**ERR, **AUTH})
    async def parse(req: m.ParseRequest, _: m.StaffUser = operator) -> m.ParseResponse:
        return await impl.parse(req)

    @studio.post("/jobs", response_model=m.JobCreated, status_code=201, operation_id="studioCreateJob",
                 responses={**ERR, **AUTH})
    async def create_job(body: m.JobCreate, user: m.StaffUser = operator) -> m.JobCreated:
        return await impl.create_job(body, user)

    @studio.get("/jobs/{job_id}", response_model=m.Job, operation_id="studioGetJob", responses={**ERR, **AUTH})
    async def get_job(job_id: str, request: Request, _: m.StaffUser = operator) -> m.Job:
        return await impl.get_job(job_id, _base(request))

    @studio.post("/jobs/{job_id}/tweak", response_model=m.JobCreated, status_code=201, operation_id="studioTweakJob",
                 responses={**ERR, **AUTH})
    async def tweak(job_id: str, req: m.TweakRequest, user: m.StaffUser = operator) -> m.JobCreated:
        return await impl.tweak(job_id, req, user)

    @studio.post("/jobs/{job_id}/fulfil", response_model=m.FulfilResponse, operation_id="studioFulfilJob",
                 responses={**ERR, **AUTH})
    async def fulfil(job_id: str, _: m.StaffUser = operator) -> m.FulfilResponse:
        return await impl.fulfil(job_id)

    @studio.post("/jobs/{job_id}/retry", response_model=m.JobCreated, operation_id="studioRetryJob",
                 responses={**ERR, **AUTH})
    async def retry(job_id: str, user: m.StaffUser = operator) -> m.JobCreated:
        return await impl.staff_retry(job_id, user)

    @studio.get("/queue", response_model=m.StaffQueue, operation_id="studioQueue", responses=AUTH)
    async def queue(request: Request, _: m.StaffUser = operator) -> m.StaffQueue:
        return await impl.staff_queue(_base(request))

    @studio.get("/profiles", response_model=m.GenaiProfiles, operation_id="studioGenaiProfiles", responses=AUTH)
    async def genai_profiles(_: m.StaffUser = operator) -> m.GenaiProfiles:
        return await impl.genai_profiles()

    # ------------------------------------------------------------------ manual mode (decision 111)
    @studio.get("/manual", response_model=m.ManualTaskList, operation_id="studioManualTasks", responses=AUTH)
    async def manual_tasks(request: Request, status: Literal["pending", "submitted", "all"] = Query("pending"),
                           _: m.StaffUser = operator) -> m.ManualTaskList:
        return await impl.manual_tasks(status, _base(request))

    @studio.get("/manual/{task_id}", response_model=m.ManualTask, operation_id="studioManualTask", responses={**ERR, **AUTH})
    async def manual_task(task_id: str, request: Request, _: m.StaffUser = operator) -> m.ManualTask:
        return await impl.manual_task(task_id, _base(request))

    @studio.post("/manual/{task_id}/result", response_model=m.ManualTask, operation_id="studioSubmitManual",
                 responses={**ERR, **AUTH, 409: {"model": m.ErrorBody}, 413: {"model": m.ErrorBody}})
    async def submit_manual(task_id: str, request: Request, file: UploadFile = File(...),
                            slot: Literal["front", "left", "back", "right"] | None = Query(None, description="views tasks: which view this is."),
                            user: m.StaffUser = operator) -> m.ManualTask:
        data = await file.read()
        if len(data) > MANUAL_MAX_BYTES:
            raise ApiError(413, f"file over {MANUAL_MAX_BYTES // 2**20} MB")
        return await impl.submit_manual(task_id, file.filename or "upload", data, user, _base(request), slot)

    # ------------------------------------------------------------------ studio library (M8)
    @studio.post("/batches", response_model=m.Batch, status_code=201, operation_id="studioCreateBatch", responses={**ERR, **AUTH})
    async def create_batch(body: m.BatchCreate, user: m.StaffUser = operator) -> m.Batch:
        return await impl.create_batch(body, user)

    @studio.get("/batches", response_model=m.BatchList, operation_id="studioListBatches", responses=AUTH)
    async def list_batches(_: m.StaffUser = operator) -> m.BatchList:
        return await impl.list_batches()

    @studio.get("/batches/{batch_id}", response_model=m.Batch, operation_id="studioGetBatch", responses={**ERR, **AUTH})
    async def get_batch(batch_id: str, _: m.StaffUser = operator) -> m.Batch:
        return await impl.get_batch(batch_id)

    @studio.post("/batches/{batch_id}/review", response_model=m.Batch, operation_id="studioReviewBatch", responses={**ERR, **AUTH})
    async def review_batch(batch_id: str, body: m.ReviewRequest, user: m.StaffUser = curator) -> m.Batch:
        return await impl.review_batch(batch_id, body, user)

    @studio.get("/library/{species}", response_model=m.LibraryItemList, operation_id="studioLibraryItems", responses={**ERR, **AUTH})
    async def library_items(species: m.Species, kind: m.ItemKind | None = Query(None), status: m.ItemStatus | None = Query(None),
                            _: m.StaffUser = operator) -> m.LibraryItemList:
        return await impl.library_items(species, kind, status)

    @studio.patch("/library/{species}/{kind}/{item_id}", response_model=m.LibraryItem, operation_id="studioEditItem",
                  responses={**ERR, **AUTH})
    async def edit_item(species: m.Species, kind: m.ItemKind, item_id: str, patch: m.LibraryItemPatch,
                        _: m.StaffUser = curator) -> m.LibraryItem:
        return await impl.edit_item(species, kind, item_id, patch)

    @studio.post("/library/{species}/{kind}/{item_id}/publish", response_model=m.LibraryItem, operation_id="studioPublishItem",
                 responses={**ERR, **AUTH})
    async def publish_item(species: m.Species, kind: m.ItemKind, item_id: str, user: m.StaffUser = curator) -> m.LibraryItem:
        return await impl.publish_item(species, kind, item_id, user)

    @studio.post("/library/{species}/{kind}/{item_id}/unpublish", response_model=m.LibraryItem, operation_id="studioUnpublishItem",
                 responses={**ERR, **AUTH})
    async def unpublish_item(species: m.Species, kind: m.ItemKind, item_id: str, _: m.StaffUser = curator) -> m.LibraryItem:
        return await impl.unpublish_item(species, kind, item_id)

    @studio.post("/releases", response_model=m.ReleaseInfo, status_code=201, operation_id="studioCreateRelease",
                 responses={**ERR, **AUTH})
    async def create_release(body: m.ReleaseCreate, user: m.StaffUser = admin) -> m.ReleaseInfo:
        return await impl.create_release(body, user)

    @studio.get("/releases", response_model=m.ReleaseList, operation_id="studioListReleases", responses=AUTH)
    async def list_releases(_: m.StaffUser = operator) -> m.ReleaseList:
        return await impl.list_releases()

    @studio.websocket("/jobs/{job_id}/events")
    async def events(ws: WebSocket, job_id: str, token: str | None = Query(None)) -> None:
        try:
            read_staff_token(impl.secret, token)
        except ApiError:
            await ws.close(code=4401, reason="staff login required")
            return
        await ws.accept()
        base = f"{'https' if ws.url.scheme == 'wss' else 'http'}://{ws.url.netloc}"
        try:
            async for ev in impl.job_events(job_id, base):
                await ws.send_text(ev.model_dump_json())
            await ws.close()
        except ApiError as e:
            await ws.close(code=4404, reason=str(e.detail)[:100])
        except (WebSocketDisconnect, asyncio.CancelledError, RuntimeError):
            pass

    # ------------------------------------------------------------------ the part library (decision 127)
    PL = impl.parts
    KIT = "/parts/{species}/{breed_id}"

    @studio.get("/parts/{species}", response_model=m.PartKitList, operation_id="studioPartKits", responses=AUTH)
    async def part_kits(species: m.Species, _: m.StaffUser = operator) -> m.PartKitList:
        return await asyncio.to_thread(PL.kits, species)

    @studio.post("/parts/{species}/upload", response_model=m.PartUploadResult, status_code=201, operation_id="studioUploadParts",
                 responses={**AUTH, 413: {"model": m.ErrorBody}, 422: {"model": m.ErrorBody}})
    async def upload_parts(species: m.Species, files: list[UploadFile] = File(...),
                           breed_id: str | None = Query(None, pattern=r"^[a-z0-9_]{1,48}$", description="Overrides the breed in the file names."),
                           scale: bool = Query(True, description="Fit each part to its breed's size guess (decision 128): parts "
                                               "exported one at a time are not in proportion. Off for parts split from one figure."),
                           user: m.StaffUser = curator) -> m.PartUploadResult:
        """Labelled GLBs, <breed>__<kind>[__<variant>].glb (docs/PARTS.md); each breed's joints are guessed at once. PNG
        masks on texture templates, <uv_layout>__<name>.png, are taken too (decision 133). A part may come as an OBJ
        with the MTL and textures it names in the same upload, quads and n-gons welcome: triangulated for Studio and the
        app, the original kept for Blender (decision 138)."""
        got = []
        for f in files:
            data = await f.read()
            if len(data) > MANUAL_MAX_BYTES:
                raise ApiError(413, f"{f.filename} is larger than {MANUAL_MAX_BYTES // 2**20} MB")
            got.append((f.filename or "", data))
        return await asyncio.to_thread(PL.upload, species, got, user.username, breed_id, scale)

    @studio.get(KIT, response_model=m.PartKit, operation_id="studioPartKit", responses={**AUTH, 404: {"model": m.ErrorBody}})
    async def part_kit(species: m.Species, breed_id: str, _: m.StaffUser = operator) -> m.PartKit:
        return await asyncio.to_thread(PL.kit, species, breed_id)

    @studio.patch(KIT + "/parts/{part_id}", response_model=m.PartKit, operation_id="studioEditPartRig", responses={**ERR, **AUTH})
    async def edit_part_rig(species: m.Species, breed_id: str, part_id: str, patch: m.PartRigPatch, _: m.StaffUser = curator) -> m.PartKit:
        """A workbench edit: a part's joint, the torso's attachments, the head's limits or a label."""
        return await asyncio.to_thread(PL.edit, species, breed_id, part_id, patch)

    @studio.post(KIT + "/parts/{part_id}/guess", response_model=m.PartKit, operation_id="studioReguessPart", responses={**ERR, **AUTH})
    async def reguess_part(species: m.Species, breed_id: str, part_id: str, _: m.StaffUser = curator) -> m.PartKit:
        """Back to the first guess for this part (forgets its workbench edits)."""
        return await asyncio.to_thread(PL.reguess, species, breed_id, part_id)

    @studio.delete(KIT + "/parts/{part_id}", response_model=m.PartKit, operation_id="studioDeletePart", responses={**ERR, **AUTH})
    async def delete_part(species: m.Species, breed_id: str, part_id: str, _: m.StaffUser = curator) -> m.PartKit:
        return await asyncio.to_thread(PL.delete, species, breed_id, part_id)

    @studio.put(KIT + "/setup", response_model=m.PartKit, operation_id="studioPartKitSetup", responses={**ERR, **AUTH})
    async def part_kit_setup(species: m.Species, breed_id: str, body: m.PartKitSetup, _: m.StaffUser = curator) -> m.PartKit:
        """The default variant per kind, the allowed poses (the default one), and symmetry."""
        return await asyncio.to_thread(PL.setup, species, breed_id, body)

    @studio.delete(KIT + "/masks/{uv_layout}/{name}", response_model=m.PartKit, operation_id="studioDeletePartMask",
                   responses={**ERR, **AUTH})
    async def delete_part_mask(species: m.Species, breed_id: str, uv_layout: str, name: str, _: m.StaffUser = curator) -> m.PartKit:
        """Remove a mask from one of the kit's texture templates (decision 152); replace one by uploading it again."""
        return await asyncio.to_thread(PL.delete_mask, species, breed_id, uv_layout, name)

    @studio.post(KIT + "/commit", response_model=m.PartKit, operation_id="studioCommitPartKit", responses={**ERR, **AUTH})
    async def commit_part_kit(species: m.Species, breed_id: str, user: m.StaffUser = curator) -> m.PartKit:
        """Freeze the kit as its next version; 409 with what stops it."""
        return await asyncio.to_thread(PL.commit, species, breed_id, user.username)

    # ------------------------------------------------------------------ customer accounts (decision 126)
    acc = APIRouter(prefix=ACCOUNT, tags=["account"])
    A = impl.accounts
    SIGNED = {401: {"model": m.ErrorBody}}

    @acc.get("/config", response_model=m.AuthConfig, operation_id="accountConfig")
    async def account_config() -> m.AuthConfig:
        return A.config()

    @acc.post("/code", response_model=m.CodeSent, status_code=202, operation_id="accountSendCode",
              responses={422: {"model": m.ErrorBody}, 429: {"model": m.ErrorBody}})
    async def send_code(body: m.CodeRequest) -> m.CodeSent:
        """Send a six-digit code to an email or phone (10 minutes; one every 30 s, ten an hour)."""
        return await asyncio.to_thread(A.send_code, body)

    @acc.post("/verify", response_model=m.AccountSession, operation_id="accountVerifyCode",
              responses={400: {"model": m.ErrorBody}, 422: {"model": m.ErrorBody}, 429: {"model": m.ErrorBody}})
    async def verify_code(body: m.CodeVerify) -> m.AccountSession:
        """Sign in with the code; the first sign-in to an email or phone creates its account."""
        return await asyncio.to_thread(A.verify_code, body)

    @acc.post("/oauth/{provider}", response_model=m.AccountSession, operation_id="accountProviderSignIn",
              responses={**SIGNED, 404: {"model": m.ErrorBody}})
    async def provider_sign_in(provider: m.Provider, body: m.ProviderSignIn) -> m.AccountSession:
        """Sign in with Apple or Google (their id token). A verified email an account already holds joins that account."""
        return await asyncio.to_thread(A.provider_sign_in, provider, body)

    @acc.get("/me", response_model=m.Account, operation_id="accountMe", responses=SIGNED)
    async def account_me(authorization: str | None = Header(None)) -> m.Account:
        return await asyncio.to_thread(A.me, _bearer(authorization))

    @acc.patch("/me", response_model=m.Account, operation_id="accountPatch", responses=SIGNED)
    async def account_patch(body: m.AccountPatch, authorization: str | None = Header(None)) -> m.Account:
        return await asyncio.to_thread(A.patch, _bearer(authorization), body)

    @acc.delete("/me", status_code=204, operation_id="accountDelete", responses=SIGNED)
    async def account_delete(authorization: str | None = Header(None)) -> Response:
        """Delete the account and everything that identifies its owner."""
        await asyncio.to_thread(A.delete, _bearer(authorization))
        return Response(status_code=204)

    @acc.post("/me/contact", response_model=m.Account, operation_id="accountAddContact",
              responses={**SIGNED, 400: {"model": m.ErrorBody}, 409: {"model": m.ErrorBody}, 422: {"model": m.ErrorBody}})
    async def account_add_contact(body: m.CodeVerify, authorization: str | None = Header(None)) -> m.Account:
        """Add or change the email or phone, with a code sent to it; it must not belong to another account."""
        return await asyncio.to_thread(A.add_contact, _bearer(authorization), body)

    @acc.delete("/me/contact/{channel}", response_model=m.Account, operation_id="accountRemoveContact",
                responses={**SIGNED, 404: {"model": m.ErrorBody}, 409: {"model": m.ErrorBody}})
    async def account_remove_contact(channel: m.Channel, authorization: str | None = Header(None)) -> m.Account:
        return await asyncio.to_thread(A.remove_contact, _bearer(authorization), channel)

    @acc.post("/me/providers/{provider}", response_model=m.Account, operation_id="accountLink",
              responses={**SIGNED, 404: {"model": m.ErrorBody}, 409: {"model": m.ErrorBody}})
    async def account_link(provider: m.Provider, body: m.ProviderSignIn, authorization: str | None = Header(None)) -> m.Account:
        """Link Apple or Google to this account; 409 when that sign-in or its email is another account's."""
        return await asyncio.to_thread(A.link, _bearer(authorization), provider, body)

    @acc.delete("/me/providers/{provider}", response_model=m.Account, operation_id="accountUnlink",
                responses={**SIGNED, 404: {"model": m.ErrorBody}, 409: {"model": m.ErrorBody}})
    async def account_unlink(provider: m.Provider, authorization: str | None = Header(None)) -> m.Account:
        return await asyncio.to_thread(A.unlink, _bearer(authorization), provider)

    @acc.post("/sign-out", status_code=204, operation_id="accountSignOut")
    async def account_sign_out(authorization: str | None = Header(None)) -> Response:
        await asyncio.to_thread(A.sign_out, _bearer(authorization))
        return Response(status_code=204)

    @acc.get("/me/orders", response_model=m.AccountOrders, operation_id="accountOrders", responses=SIGNED)
    async def account_orders(authorization: str | None = Header(None)) -> m.AccountOrders:
        return await impl.account_orders(_bearer(authorization))

    @acc.post("/me/devices", response_model=m.Device, status_code=201, operation_id="accountAddDevice", responses=SIGNED)
    async def account_add_device(body: m.Device, authorization: str | None = Header(None)) -> m.Device:
        """Register this device for push notifications (a Firebase Cloud Messaging token)."""
        return await asyncio.to_thread(A.add_device, _bearer(authorization), body)

    @acc.delete("/me/devices", status_code=204, operation_id="accountRemoveDevice", responses=SIGNED)
    async def account_remove_device(token: str = Query(..., min_length=10), authorization: str | None = Header(None)) -> Response:
        await asyncio.to_thread(A.remove_device, _bearer(authorization), token)
        return Response(status_code=204)

    return [meta, kiosk, studio, acc]


def make_app(impl: ApiImpl, title: str = "PetPop API", lifespan=None) -> FastAPI:
    app = FastAPI(title=title, version=m.API_VERSION, docs_url=f"{API_PREFIX}/docs",
                  openapi_url=f"{API_PREFIX}/openapi.json", lifespan=lifespan)
    for router in make_routers(impl):
        app.include_router(router)
    # The customer app in its Capacitor shell runs at capacitor://localhost (iOS) or https://localhost (Android)
    # and calls this API across origins (decision 122). PETPOP_CORS_ORIGINS adds others (a hosted web app).
    from fastapi.middleware.cors import CORSMiddleware

    origins = ["capacitor://localhost", "https://localhost", "http://localhost"]
    origins += [o.strip() for o in os.environ.get("PETPOP_CORS_ORIGINS", "").split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status)

    app.openapi = lambda: contract_openapi(app)  # type: ignore[method-assign]
    return app


# --------------------------------------------------------------------------- OpenAPI document

def _schema_components(name: str, file: str) -> dict[str, Any]:
    """A JSON Schema from data/schema/ as OpenAPI components: <name> plus <name>_<def> for each $defs entry."""
    raw = json.loads(json.dumps(load_schema(file)))
    defs = raw.pop("$defs", {})
    for k in ("$schema", "$id"):
        raw.pop(k, None)

    def fix(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node and node["$ref"].startswith("#/$defs/"):
                node["$ref"] = f"#/components/schemas/{name}_" + node["$ref"].split("/")[-1]
            return {k: fix(v) for k, v in node.items()}
        if isinstance(node, list):
            return [fix(v) for v in node]
        return node

    comps = {name: fix(raw)}
    for k, v in defs.items():
        comps[f"{name}_{k}"] = fix(v)
    return comps


def _petspec_components() -> dict[str, Any]:
    comps = _schema_components("PetSpec", "petspec.schema.json")
    comps["PetSpecPatch"] = {
        "type": "object",
        "additionalProperties": True,
        "title": "PetSpecPatch",
        "description": "Deep-partial PetSpec: any subset of PetSpec fields, merged over the current spec.",
    }
    return comps


def contract_openapi(app: FastAPI) -> dict[str, Any]:
    if app.openapi_schema:
        return app.openapi_schema
    doc = get_openapi(title="PetPop API", version=m.API_VERSION, routes=app.routes,
                      description="PetPop API (BRIEF Sections 9 and 17): /kiosk for the customer kiosk, /studio for staff. "
                                  "Source of truth: data/schema/openapi.json.")
    def swap(node: Any) -> Any:
        if isinstance(node, dict):
            if "x-petpop-ref" in node:
                return {"$ref": f"#/components/schemas/{node['x-petpop-ref']}"}
            return {k: swap(v) for k, v in node.items()}
        if isinstance(node, list):
            return [swap(v) for v in node]
        return node

    doc = swap(doc)
    comps = doc.setdefault("components", {}).setdefault("schemas", {})
    comps.update(_petspec_components())
    comps.update(_schema_components("Composition2", "composition.schema.json"))
    comps.update(_schema_components("Composition3", "composition3.schema.json"))  # a figure of part kits (decision 134)
    comps["Composition"] = {"title": "Composition", "description": "The order record: 2.0 on a whole-figure mesh, 3.0 of part kits, 3.1 a figure or a head-only kit's bust.",
                            "oneOf": [{"$ref": "#/components/schemas/Composition2"}, {"$ref": "#/components/schemas/Composition3"}]}
    comps.update(_schema_components("ReleaseManifest", "release.schema.json"))
    comps["ProgressEvent"] = swap(m.ProgressEvent.model_json_schema(ref_template="#/components/schemas/{model}"))
    doc["paths"][f"{STUDIO}/jobs/{{job_id}}/events"] = {
        "get": {
            "operationId": "studioJobEvents",
            "tags": ["studio"],
            "summary": "WebSocket progress stream",
            "description": "WebSocket. Each text frame is a ProgressEvent JSON; the server closes after the job "
                           "reaches done, failed or fulfilled. Browsers cannot send headers on a WebSocket, so the "
                           "staff token goes in the `token` query parameter. Close code 4401 means no valid token, "
                           "4404 unknown job.",
            "x-websocket": True,
            "parameters": [{"name": "job_id", "in": "path", "required": True, "schema": {"type": "string"}},
                           {"name": "token", "in": "query", "required": True, "schema": {"type": "string"}}],
            "responses": {"101": {"description": "Switching protocols",
                                  "content": {"application/json": {
                                      "schema": {"$ref": "#/components/schemas/ProgressEvent"}}}}},
        }
    }
    app.openapi_schema = doc
    return doc


def openapi_text(app: FastAPI) -> str:
    return json.dumps(app.openapi(), indent=1, sort_keys=True) + "\n"
