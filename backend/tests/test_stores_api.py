"""API integration tests for Phase 2 routes, ownership, and demo mode."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.constants import (
    API_V1_PREFIX,
    DEMO_MAX_ACTIVE_SESSIONS,
    DEMO_MAX_EDITS,
    ERR_CODE_BOUNDARY,
    ERR_CODE_CONFLICT,
    ERR_CODE_DEMO_CAPACITY,
    ERR_CODE_DEMO_EXPIRED,
    ERR_CODE_DEMO_LIMIT,
    ERR_CODE_FORBIDDEN,
    ERR_CODE_NOT_FOUND,
    ERR_CODE_RATE_LIMIT,
    ERR_CODE_UNAUTHORIZED,
    ERR_CODE_VALIDATION,
    HEADER_DEMO_SESSION,
    RATE_LIMIT_DEMO_CREATE_MAX,
)
from app.main import create_app
from app.models.user import User, UserSpec
from app.security import hash_password
from app.seed import run_seed
from app.storage.database import DatabaseManager
from app.storage.user_repository import UserRepository
from tests.test_security_and_settings import make_test_settings


def _login(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        f"{API_V1_PREFIX}/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


async def _create_second_manager(db_path: str, username: str, password: str) -> None:
    db = DatabaseManager(db_path)
    await db.initialize()
    try:
        repo = UserRepository(db)
        await repo.create_user(
            User(
                UserSpec(
                    user_id="manager-two",
                    username=username,
                    hashed_password=hash_password(password),
                    role="manager",
                )
            )
        )
    finally:
        await db.close()


class TestStoresApiPhase2(unittest.TestCase):
    def test_manager_store_shelf_product_crud_and_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = str(Path(tmp_dir) / "stores.db")
            settings = make_test_settings(db_path=db_path)
            asyncio.run(run_seed(settings))

            app = create_app(settings)
            with TestClient(app) as client:
                token = _login(
                    client,
                    settings.seed_manager_username,
                    settings.seed_manager_password,
                )
                headers = {"Authorization": f"Bearer {token}"}

                created_store = client.post(
                    f"{API_V1_PREFIX}/stores",
                    headers=headers,
                    json={
                        "name": "Bosphorus Market",
                        "location": "Besiktas",
                        "size": {"width": 20.0, "height": 15.0},
                    },
                )
                self.assertEqual(created_store.status_code, 201)
                store_id = created_store.json()["supermarket_id"]
                self.assertIsNone(created_store.json()["demo_status"])

                listing = client.get(f"{API_V1_PREFIX}/stores", headers=headers)
                self.assertEqual(listing.status_code, 200)
                self.assertEqual(len(listing.json()["stores"]), 1)

                shelf1 = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves",
                    headers=headers,
                    json={
                        "shelf_number": 1,
                        "label": "Dairy",
                        "rect": {"x": 1.0, "y": 1.0, "width": 4.0, "height": 2.0},
                    },
                )
                self.assertEqual(shelf1.status_code, 201)
                self.assertEqual(shelf1.json()["shape"], "rectangle")
                self.assertEqual(shelf1.json()["rotation"], 0)

                shelf2 = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves",
                    headers=headers,
                    json={
                        "shelf_number": 2,
                        "label": "Snacks",
                        "rect": {"x": 8.0, "y": 1.0, "width": 4.0, "height": 2.0},
                        "shape": "capsule",
                        "rotation": 90,
                    },
                )
                self.assertEqual(shelf2.status_code, 201)
                self.assertEqual(shelf2.json()["shape"], "capsule")
                self.assertEqual(shelf2.json()["rotation"], 90)

                # Shrinking store below shelf 2 right edge (12.0) fails cleanly.
                bad_shrink = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}",
                    headers=headers,
                    json={"size": {"width": 10.0, "height": 15.0}},
                )
                self.assertEqual(bad_shrink.status_code, 400)
                self.assertEqual(bad_shrink.json()["code"], ERR_CODE_BOUNDARY)

                moved_shelf2 = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/2",
                    headers=headers,
                    json={
                        "label": "Dry Snacks",
                        "rect": {"x": 6.0, "y": 1.0, "width": 3.0, "height": 2.0},
                        "shape": "triangle",
                        "rotation": 180,
                    },
                )
                self.assertEqual(moved_shelf2.status_code, 200)
                self.assertEqual(moved_shelf2.json()["label"], "Dry Snacks")
                self.assertEqual(moved_shelf2.json()["shape"], "triangle")
                self.assertEqual(moved_shelf2.json()["rotation"], 180)

                bad_shelf_shape = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves",
                    headers=headers,
                    json={
                        "shelf_number": 9,
                        "label": "Invalid Shape",
                        "rect": {"x": 0.0, "y": 10.0, "width": 2.0, "height": 1.0},
                        "shape": "star",
                        "rotation": 45,
                    },
                )
                self.assertEqual(bad_shelf_shape.status_code, 422)
                self.assertEqual(bad_shelf_shape.json()["code"], ERR_CODE_VALIDATION)

                prod = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/products",
                    headers=headers,
                    json={
                        "name": "100% Organic Milk",
                        "barcode": "8690123456789",
                        "expiration_date": "2027-02-01",
                        "shelf_number": 1,
                    },
                )
                self.assertEqual(prod.status_code, 201)
                self.assertEqual(prod.json()["pos_x"], 0.5)
                self.assertEqual(prod.json()["pos_y"], 0.5)
                product_id = prod.json()["product_id"]

                dup_barcode = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/products",
                    headers=headers,
                    json={
                        "name": "Duplicate Barcode Item",
                        "barcode": "8690123456789",
                        "expiration_date": "2027-03-01",
                        "shelf_number": 2,
                    },
                )
                self.assertEqual(dup_barcode.status_code, 409)
                self.assertEqual(dup_barcode.json()["code"], ERR_CODE_CONFLICT)

                non_empty_del = client.delete(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/1",
                    headers=headers,
                )
                self.assertEqual(non_empty_del.status_code, 409)
                self.assertEqual(non_empty_del.json()["code"], ERR_CODE_CONFLICT)

                moved_prod = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/products/{product_id}",
                    headers=headers,
                    json={
                        "shelf_number": 2,
                        "name": "100% Organic Milk Updated",
                        "pos_x": 0.25,
                        "pos_y": 0.85,
                    },
                )
                self.assertEqual(moved_prod.status_code, 200)
                self.assertEqual(moved_prod.json()["shelf_number"], 2)
                self.assertEqual(moved_prod.json()["pos_x"], 0.25)
                self.assertEqual(moved_prod.json()["pos_y"], 0.85)

                bad_prod_pos = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/products/{product_id}",
                    headers=headers,
                    json={"pos_x": 1.5},
                )
                self.assertEqual(bad_prod_pos.status_code, 422)
                self.assertEqual(bad_prod_pos.json()["code"], ERR_CODE_VALIDATION)

                search_literal_pct = client.get(
                    f"{API_V1_PREFIX}/stores/{store_id}/products/search",
                    headers=headers,
                    params={"q": "100%"},
                )
                self.assertEqual(search_literal_pct.status_code, 200)
                self.assertEqual(len(search_literal_pct.json()["products"]), 1)

                search_barcode = client.get(
                    f"{API_V1_PREFIX}/stores/{store_id}/products/search",
                    headers=headers,
                    params={"q": "3456789"},
                )
                self.assertEqual(search_barcode.status_code, 200)
                self.assertEqual(len(search_barcode.json()["products"]), 1)

                force_del_shelf = client.delete(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/2",
                    headers=headers,
                    params={"force": "true"},
                )
                self.assertEqual(force_del_shelf.status_code, 200)

                unauth_stores = client.get(f"{API_V1_PREFIX}/stores")
                self.assertEqual(unauth_stores.status_code, 401)

                empty_patch = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}",
                    headers=headers,
                    json={},
                )
                self.assertEqual(empty_patch.status_code, 422)
                self.assertEqual(empty_patch.json()["code"], ERR_CODE_VALIDATION)

                updated_store = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}",
                    headers=headers,
                    json={"name": "Bosphorus Flagship"},
                )
                self.assertEqual(updated_store.status_code, 200)
                self.assertEqual(updated_store.json()["name"], "Bosphorus Flagship")

                overlap_shelf = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves",
                    headers=headers,
                    json={
                        "shelf_number": 3,
                        "label": "Overlap",
                        "rect": {"x": 2.0, "y": 1.5, "width": 3.0, "height": 2.0},
                    },
                )
                self.assertEqual(overlap_shelf.status_code, 409)
                self.assertEqual(overlap_shelf.json()["code"], ERR_CODE_CONFLICT)

                oob_shelf = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves",
                    headers=headers,
                    json={
                        "shelf_number": 4,
                        "label": "OutOfBounds",
                        "rect": {"x": 18.0, "y": 1.0, "width": 4.0, "height": 2.0},
                    },
                )
                self.assertEqual(oob_shelf.status_code, 400)
                self.assertEqual(oob_shelf.json()["code"], ERR_CODE_BOUNDARY)

                deleted_with_shelf = client.delete(
                    f"{API_V1_PREFIX}/stores/{store_id}/products/{product_id}",
                    headers=headers,
                )
                self.assertEqual(deleted_with_shelf.status_code, 404)
                self.assertEqual(deleted_with_shelf.json()["code"], ERR_CODE_NOT_FOUND)

                shelf1_prod = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/products",
                    headers=headers,
                    json={
                        "name": "Fresh Cheese",
                        "barcode": "8690123456790",
                        "expiration_date": "2027-04-01",
                        "shelf_number": 1,
                    },
                )
                self.assertEqual(shelf1_prod.status_code, 201)
                shelf1_prod_id = shelf1_prod.json()["product_id"]

                del_prod = client.delete(
                    f"{API_V1_PREFIX}/stores/{store_id}/products/{shelf1_prod_id}",
                    headers=headers,
                )
                self.assertEqual(del_prod.status_code, 200)

                del_store = client.delete(
                    f"{API_V1_PREFIX}/stores/{store_id}",
                    headers=headers,
                )
                self.assertEqual(del_store.status_code, 200)

                after_del = client.get(f"{API_V1_PREFIX}/stores/{store_id}", headers=headers)
                self.assertEqual(after_del.status_code, 404)
                self.assertEqual(after_del.json()["code"], ERR_CODE_NOT_FOUND)

    def test_permissions_and_ownership_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = str(Path(tmp_dir) / "iso.db")
            settings = make_test_settings(db_path=db_path)
            asyncio.run(run_seed(settings))
            asyncio.run(_create_second_manager(db_path, "manager_two", "StrongPass222!"))

            app = create_app(settings)
            with TestClient(app) as client:
                token_one = _login(
                    client,
                    settings.seed_manager_username,
                    settings.seed_manager_password,
                )
                token_two = _login(client, "manager_two", "StrongPass222!")

                store_resp = client.post(
                    f"{API_V1_PREFIX}/stores",
                    headers={"Authorization": f"Bearer {token_one}"},
                    json={
                        "name": "Owner One Store",
                        "location": "Izmir",
                        "size": {"width": 15.0, "height": 15.0},
                    },
                )
                owner_store_id = store_resp.json()["supermarket_id"]

                # Second manager cannot access or mutate first manager's store.
                other_get = client.get(
                    f"{API_V1_PREFIX}/stores/{owner_store_id}",
                    headers={"Authorization": f"Bearer {token_two}"},
                )
                self.assertEqual(other_get.status_code, 404)

                # Demo user cannot access permanent store or manager auth endpoint.
                demo_resp = client.post(f"{API_V1_PREFIX}/demo/session")
                self.assertEqual(demo_resp.status_code, 201)
                demo_id = demo_resp.json()["session_id"]

                demo_me = client.get(
                    f"{API_V1_PREFIX}/auth/me",
                    headers={HEADER_DEMO_SESSION: demo_id},
                )
                self.assertEqual(demo_me.status_code, 401)
                self.assertEqual(demo_me.json()["code"], ERR_CODE_UNAUTHORIZED)

                demo_access_perm = client.get(
                    f"{API_V1_PREFIX}/stores/{owner_store_id}",
                    headers={HEADER_DEMO_SESSION: demo_id},
                )
                self.assertEqual(demo_access_perm.status_code, 404)

                # Malformed Authorization header never falls back to demo session.
                malformed = client.get(
                    f"{API_V1_PREFIX}/stores",
                    headers={
                        "Authorization": "InvalidScheme xyz",
                        HEADER_DEMO_SESSION: demo_id,
                    },
                )
                self.assertEqual(malformed.status_code, 401)

                # Unknown role blocked with 403 on protected manager endpoint.
                db = app.state.db
                asyncio.run(self._force_role_update(db, settings.seed_manager_username))
                forbidden_me = client.get(
                    f"{API_V1_PREFIX}/auth/me",
                    headers={"Authorization": f"Bearer {token_one}"},
                )
                self.assertEqual(forbidden_me.status_code, 403)
                self.assertEqual(forbidden_me.json()["code"], ERR_CODE_FORBIDDEN)

    async def _force_role_update(self, db: object, username: str) -> None:
        from app.storage.database import DatabaseManager as DbMgr

        assert isinstance(db, DbMgr)
        async with db.transaction() as conn:
            await conn.execute(
                "UPDATE users SET role = 'guest' WHERE username = ?",
                (username,),
            )

    def test_demo_mode_25_edits_410_and_cross_session_barcodes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            settings = make_test_settings(db_path=str(Path(tmp_dir) / "demo.db"))
            app = create_app(settings)
            with TestClient(app) as client:
                unknown = client.get(
                    f"{API_V1_PREFIX}/stores",
                    headers={HEADER_DEMO_SESSION: "nonexistent-session"},
                )
                self.assertEqual(unknown.status_code, 410)
                self.assertEqual(unknown.json()["code"], ERR_CODE_DEMO_EXPIRED)

                s1_resp = client.post(f"{API_V1_PREFIX}/demo/session")
                s2_resp = client.post(f"{API_V1_PREFIX}/demo/session")
                self.assertEqual(s1_resp.status_code, 201)
                self.assertEqual(s2_resp.status_code, 201)
                s1_headers = {HEADER_DEMO_SESSION: s1_resp.json()["session_id"]}
                s2_headers = {HEADER_DEMO_SESSION: s2_resp.json()["session_id"]}

                demo_store = client.get(f"{API_V1_PREFIX}/stores/demo-central", headers=s1_headers)
                self.assertEqual(demo_store.status_code, 200)
                demo_shelves = {s["shelf_number"]: s for s in demo_store.json()["shelves"]}
                self.assertEqual(demo_shelves[2]["shape"], "capsule")
                self.assertEqual(demo_shelves[3]["rotation"], 90)
                self.assertEqual(demo_shelves[1]["products"][0]["pos_y"], 0.75)

                # Same barcode allowed across separate demo sessions.
                for headers in (s1_headers, s2_headers):
                    add_resp = client.post(
                        f"{API_V1_PREFIX}/stores/demo-central/products",
                        headers=headers,
                        json={
                            "name": "Cross Session Tea",
                            "barcode": "8690888777666",
                            "expiration_date": "2027-08-01",
                            "shelf_number": 1,
                            "pos_x": 0.2,
                            "pos_y": 0.3,
                        },
                    )
                    self.assertEqual(add_resp.status_code, 201)
                    self.assertEqual(add_resp.json()["pos_x"], 0.2)
                    self.assertEqual(add_resp.json()["pos_y"], 0.3)
                    self.assertEqual(
                        add_resp.json()["demo_status"]["remaining_edits"],
                        DEMO_MAX_EDITS - 1,
                    )

                # Failed conflict edit must not consume remaining demo edits.
                dup_resp = client.post(
                    f"{API_V1_PREFIX}/stores/demo-central/products",
                    headers=s1_headers,
                    json={
                        "name": "Duplicate Tea",
                        "barcode": "8690888777666",
                        "expiration_date": "2027-08-01",
                        "shelf_number": 2,
                    },
                )
                self.assertEqual(dup_resp.status_code, 409)

                status_resp = client.get(f"{API_V1_PREFIX}/demo/session", headers=s1_headers)
                self.assertEqual(status_resp.status_code, 200)
                self.assertEqual(status_resp.json()["remaining_edits"], DEMO_MAX_EDITS - 1)

                # Consume remaining 24 edits exactly to 0.
                for idx in range(DEMO_MAX_EDITS - 1):
                    resp = client.post(
                        f"{API_V1_PREFIX}/stores/demo-central/products",
                        headers=s1_headers,
                        json={
                            "name": f"Demo Item {idx}",
                            "barcode": f"86905550{idx:04d}",
                            "expiration_date": "2027-09-01",
                            "shelf_number": 3,
                        },
                    )
                    self.assertEqual(resp.status_code, 201)
                    self.assertEqual(
                        resp.json()["demo_status"]["remaining_edits"],
                        DEMO_MAX_EDITS - 2 - idx,
                    )

                # 26th edit hits exact limit (429), reads still succeed.
                over_limit = client.post(
                    f"{API_V1_PREFIX}/stores/demo-central/products",
                    headers=s1_headers,
                    json={
                        "name": "Overflow Item",
                        "barcode": "869055599999",
                        "expiration_date": "2027-09-01",
                        "shelf_number": 3,
                    },
                )
                self.assertEqual(over_limit.status_code, 429)
                self.assertEqual(over_limit.json()["code"], ERR_CODE_DEMO_LIMIT)

                search_after_limit = client.get(
                    f"{API_V1_PREFIX}/stores/demo-central/products/search",
                    headers=s1_headers,
                    params={"q": "Tea"},
                )
                self.assertEqual(search_after_limit.status_code, 200)
                self.assertEqual(len(search_after_limit.json()["products"]), 1)

                # Ending demo session makes subsequent calls return 410 Gone.
                del_demo = client.delete(f"{API_V1_PREFIX}/demo/session", headers=s1_headers)
                self.assertEqual(del_demo.status_code, 200)
                after_end = client.get(f"{API_V1_PREFIX}/demo/session", headers=s1_headers)
                self.assertEqual(after_end.status_code, 410)
                self.assertEqual(after_end.json()["code"], ERR_CODE_DEMO_EXPIRED)

    def test_demo_session_creation_ip_rate_limit_and_capacity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            settings = make_test_settings(db_path=str(Path(tmp_dir) / "ratelimit.db"))
            app = create_app(settings)
            with TestClient(app) as client:
                for _ in range(RATE_LIMIT_DEMO_CREATE_MAX):
                    resp = client.post(f"{API_V1_PREFIX}/demo/session")
                    self.assertEqual(resp.status_code, 201)

                blocked = client.post(f"{API_V1_PREFIX}/demo/session")
                self.assertEqual(blocked.status_code, 429)
                self.assertEqual(blocked.json()["code"], ERR_CODE_RATE_LIMIT)
                self.assertIn("retry-after", blocked.headers)

                # Fill manager capacity and bypass IP limit via fresh limiter reset.
                app.state.rate_limiter._buckets.clear()
                app.state.demo_manager._max_sessions = DEMO_MAX_ACTIVE_SESSIONS
                for _ in range(DEMO_MAX_ACTIVE_SESSIONS - RATE_LIMIT_DEMO_CREATE_MAX):
                    app.state.rate_limiter._buckets.clear()
                    self.assertEqual(client.post(f"{API_V1_PREFIX}/demo/session").status_code, 201)
                app.state.rate_limiter._buckets.clear()
                cap_resp = client.post(f"{API_V1_PREFIX}/demo/session")
                self.assertEqual(cap_resp.status_code, 503)
                self.assertEqual(cap_resp.json()["code"], ERR_CODE_DEMO_CAPACITY)
