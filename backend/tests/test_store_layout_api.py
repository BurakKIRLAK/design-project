"""API integration tests for Phase 7 endpoints and demo accounting."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.constants import (
    API_V1_PREFIX,
    DEFAULT_AISLE_GAP_M,
    DEMO_MAX_EDITS,
    ERR_CODE_BOUNDARY,
    ERR_CODE_CONFLICT,
    ERR_CODE_DEMO_LIMIT,
    ERR_CODE_NOT_FOUND,
    ERR_CODE_VALIDATION,
    HEADER_DEMO_SESSION,
    VALID_FIXTURE_TYPES,
    VALID_SHELF_COLORS,
    VALID_SHELF_ICONS,
    VALID_SHELF_TYPES,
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
                    user_id="manager-p7-two",
                    username=username,
                    hashed_password=hash_password(password),
                    role="manager",
                )
            )
        )
    finally:
        await db.close()


class TestPhase7Api(unittest.TestCase):
    def test_config_exposes_phase7_enums_and_expiry_safe_colors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            app = create_app(make_test_settings(db_path=str(Path(tmp_dir) / "cfg.db")))
            with TestClient(app) as client:
                resp = client.get(f"{API_V1_PREFIX}/config")
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["shelf_limits"]["types"], list(VALID_SHELF_TYPES))
                self.assertEqual(body["shelf_limits"]["colors"], list(VALID_SHELF_COLORS))
                self.assertEqual(body["shelf_limits"]["icons"], list(VALID_SHELF_ICONS))
                self.assertEqual(body["fixture_limits"]["types"], list(VALID_FIXTURE_TYPES))
                self.assertEqual(body["aisle_limits"]["default_gap_m"], DEFAULT_AISLE_GAP_M)
                palette_names = [item["name"] for item in body["shelf_color_palette"]]
                self.assertEqual(palette_names, list(VALID_SHELF_COLORS))
                for forbidden in ("yellow", "red", "amber", "orange"):
                    self.assertNotIn(forbidden, palette_names)

    def test_manager_fixtures_batch_layout_clone_and_templates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = str(Path(tmp_dir) / "p7.db")
            settings = make_test_settings(db_path=db_path)
            asyncio.run(run_seed(settings))
            asyncio.run(_create_second_manager(db_path, "manager_two", "StrongPass222!"))

            app = create_app(settings)
            with TestClient(app) as client:
                token_one = _login(
                    client, settings.seed_manager_username, settings.seed_manager_password
                )
                token_two = _login(client, "manager_two", "StrongPass222!")
                h1 = {"Authorization": f"Bearer {token_one}"}
                h2 = {"Authorization": f"Bearer {token_two}"}

                store_resp = client.post(
                    f"{API_V1_PREFIX}/stores",
                    headers=h1,
                    json={
                        "name": "Phase7 Store",
                        "location": "Kadikoy",
                        "size": {"width": 20.0, "height": 14.0},
                    },
                )
                self.assertEqual(store_resp.status_code, 201)
                store_id = store_resp.json()["supermarket_id"]

                # Styled shelves.
                s1 = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves",
                    headers=h1,
                    json={
                        "shelf_number": 1,
                        "label": "Cooler",
                        "rect": {"x": 1.0, "y": 1.0, "width": 3.0, "height": 1.5},
                        "shelf_type": "wall_cooler",
                        "color": "teal",
                        "icon": "snowflake",
                    },
                )
                self.assertEqual(s1.status_code, 201)
                self.assertEqual(s1.json()["shelf_type"], "wall_cooler")
                self.assertEqual(s1.json()["color"], "teal")

                s2 = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves",
                    headers=h1,
                    json={
                        "shelf_number": 2,
                        "label": "Dry",
                        "rect": {"x": 5.0, "y": 1.0, "width": 3.0, "height": 1.5},
                    },
                )
                self.assertEqual(s2.status_code, 201)

                # Add product to test cloning barcode preservation.
                prod = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/products",
                    headers=h1,
                    json={
                        "name": "Sparkling Water",
                        "barcode": "8690123456789",
                        "expiration_date": "2027-06-01",
                        "shelf_number": 1,
                    },
                )
                self.assertEqual(prod.status_code, 201)

                # Fixtures: fire_exit, swing_door, checkout, storage_zone.
                fire = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/fixtures",
                    headers=h1,
                    json={
                        "fixture_type": "fire_exit",
                        "label": "East Fire Exit",
                        "rect": {"x": 19.5, "y": 5.0, "width": 0.5, "height": 2.0},
                        "rotation": 90,
                        "open_side": "left",
                    },
                )
                self.assertEqual(fire.status_code, 201)

                swing = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/fixtures",
                    headers=h1,
                    json={
                        "fixture_type": "swing_door",
                        "label": "Main Door",
                        "rect": {"x": 10.0, "y": 13.5, "width": 2.0, "height": 0.5},
                        "rotation": 180,
                        "open_side": "left",
                    },
                )
                self.assertEqual(swing.status_code, 201)
                swing_id = swing.json()["fixture_id"]

                storage = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/fixtures",
                    headers=h1,
                    json={
                        "fixture_type": "storage_zone",
                        "label": "Back Storage",
                        "rect": {"x": 13.0, "y": 0.5, "width": 5.0, "height": 3.5},
                    },
                )
                self.assertEqual(storage.status_code, 201)
                storage_id = storage.json()["fixture_id"]

                # Fire exit clearance blocks shelf; swing door clearance warns softly.
                blocked_fire = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves",
                    headers=h1,
                    json={
                        "shelf_number": 3,
                        "label": "Blocked",
                        "rect": {"x": 18.0, "y": 5.5, "width": 1.0, "height": 1.0},
                    },
                )
                self.assertEqual(blocked_fire.status_code, 409)
                self.assertEqual(blocked_fire.json()["code"], ERR_CODE_CONFLICT)

                warned_shelf = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves",
                    headers=h1,
                    json={
                        "shelf_number": 3,
                        "label": "Near Entry",
                        "rect": {"x": 10.0, "y": 12.0, "width": 2.0, "height": 1.0},
                    },
                )
                self.assertEqual(warned_shelf.status_code, 201)
                self.assertEqual(len(warned_shelf.json()["warnings"]), 1)

                storage_shelf = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves",
                    headers=h1,
                    json={
                        "shelf_number": 4,
                        "label": "Storage Rack",
                        "rect": {"x": 13.5, "y": 1.0, "width": 2.0, "height": 1.5},
                    },
                )
                self.assertEqual(storage_shelf.status_code, 201)
                self.assertEqual(
                    client.delete(
                        f"{API_V1_PREFIX}/stores/{store_id}/shelves/4",
                        headers=h1,
                    ).status_code,
                    200,
                )

                updated_swing = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/fixtures/{swing_id}",
                    headers=h1,
                    json={"label": "Updated Main Door", "open_side": "right"},
                )
                self.assertEqual(updated_swing.status_code, 200)
                self.assertEqual(updated_swing.json()["label"], "Updated Main Door")
                self.assertEqual(updated_swing.json()["open_side"], "right")

                fixture_conflict = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/fixtures/{swing_id}",
                    headers=h1,
                    json={"rect": {"x": 1.0, "y": 1.0, "width": 2.0, "height": 1.0}},
                )
                self.assertEqual(fixture_conflict.status_code, 409)
                self.assertEqual(fixture_conflict.json()["code"], ERR_CODE_CONFLICT)

                other_fixture_del = client.delete(
                    f"{API_V1_PREFIX}/stores/{store_id}/fixtures/{storage_id}",
                    headers=h2,
                )
                self.assertEqual(other_fixture_del.status_code, 404)
                self.assertEqual(other_fixture_del.json()["code"], ERR_CODE_NOT_FOUND)

                self.assertEqual(
                    client.delete(
                        f"{API_V1_PREFIX}/stores/{store_id}/fixtures/{storage_id}",
                        headers=h1,
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    client.delete(
                        f"{API_V1_PREFIX}/stores/{store_id}/fixtures/{storage_id}",
                        headers=h1,
                    ).status_code,
                    404,
                )

                # Atomic batch layout rollback on collision, then successful swap.
                bad_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/batch-layout",
                    headers=h1,
                    json={
                        "shelves": [
                            {
                                "shelf_number": 1,
                                "rect": {"x": 1.0, "y": 4.0, "width": 3.0, "height": 1.5},
                            },
                            {
                                "shelf_number": 2,
                                "rect": {"x": 18.0, "y": 5.5, "width": 1.0, "height": 1.5},
                            },
                        ]
                    },
                )
                self.assertEqual(bad_batch.status_code, 409)
                reloaded_after_bad = client.get(f"{API_V1_PREFIX}/stores/{store_id}", headers=h1)
                shelves_map = {s["shelf_number"]: s for s in reloaded_after_bad.json()["shelves"]}
                self.assertEqual(shelves_map[1]["y"], 1.0)

                good_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/batch-layout",
                    headers=h1,
                    json={
                        "shelves": [
                            {
                                "shelf_number": 1,
                                "rect": {"x": 5.0, "y": 1.0, "width": 3.0, "height": 1.5},
                                "rotation": 90,
                            },
                            {
                                "shelf_number": 2,
                                "rect": {"x": 1.0, "y": 1.0, "width": 3.0, "height": 1.5},
                                "rotation": 180,
                            },
                        ]
                    },
                )
                self.assertEqual(good_batch.status_code, 200)

                oob_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/batch-layout",
                    headers=h1,
                    json={
                        "shelves": [
                            {
                                "shelf_number": 1,
                                "rect": {"x": 18.5, "y": 1.0, "width": 3.0, "height": 1.5},
                            }
                        ]
                    },
                )
                self.assertEqual(oob_batch.status_code, 400)
                self.assertEqual(oob_batch.json()["code"], ERR_CODE_BOUNDARY)

                shelf_overlap_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/batch-layout",
                    headers=h1,
                    json={
                        "shelves": [
                            {
                                "shelf_number": 1,
                                "rect": {"x": 10.0, "y": 11.5, "width": 2.0, "height": 1.0},
                            }
                        ]
                    },
                )
                self.assertEqual(shelf_overlap_batch.status_code, 409)
                self.assertEqual(shelf_overlap_batch.json()["code"], ERR_CODE_CONFLICT)

                empty_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/batch-layout",
                    headers=h1,
                    json={"shelves": []},
                )
                self.assertEqual(empty_batch.status_code, 422)
                self.assertEqual(empty_batch.json()["code"], ERR_CODE_VALIDATION)

                missing_shelf_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/batch-layout",
                    headers=h1,
                    json={
                        "shelves": [
                            {
                                "shelf_number": 999,
                                "rect": {"x": 1.0, "y": 4.0, "width": 2.0, "height": 1.0},
                            }
                        ]
                    },
                )
                self.assertEqual(missing_shelf_batch.status_code, 404)
                self.assertEqual(missing_shelf_batch.json()["code"], ERR_CODE_NOT_FOUND)

                warn_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/batch-layout",
                    headers=h1,
                    json={
                        "shelves": [
                            {
                                "shelf_number": 3,
                                "rect": {"x": 10.5, "y": 12.0, "width": 2.0, "height": 1.0},
                            }
                        ]
                    },
                )
                self.assertEqual(warn_batch.status_code, 200)
                self.assertEqual(len(warn_batch.json()["warnings"]), 1)

                other_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/{store_id}/shelves/batch-layout",
                    headers=h2,
                    json={
                        "shelves": [
                            {
                                "shelf_number": 1,
                                "rect": {"x": 5.0, "y": 1.0, "width": 3.0, "height": 1.5},
                            }
                        ]
                    },
                )
                self.assertEqual(other_batch.status_code, 404)

                # Clone with and without products.
                clone_full = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/clone",
                    headers=h1,
                    json={"name": "Cloned Full", "location": "Moda", "include_products": True},
                )
                self.assertEqual(clone_full.status_code, 201)
                self.assertEqual(len(clone_full.json()["shelves"]), 3)
                self.assertEqual(len(clone_full.json()["fixtures"]), 2)
                cloned_prods = [p for sh in clone_full.json()["shelves"] for p in sh["products"]]
                self.assertEqual(len(cloned_prods), 1)
                self.assertEqual(cloned_prods[0]["barcode"], "8690123456789")

                clone_layout = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/clone",
                    headers=h1,
                    json={
                        "name": "Cloned Layout",
                        "location": "Besiktas",
                        "include_products": False,
                    },
                )
                self.assertEqual(clone_layout.status_code, 201)
                clone_full_id = clone_full.json()["supermarket_id"]
                dup_clone_prod = client.post(
                    f"{API_V1_PREFIX}/stores/{clone_full_id}/products",
                    headers=h1,
                    json={
                        "name": "Duplicate In Clone",
                        "barcode": "8690123456789",
                        "expiration_date": "2027-07-01",
                        "shelf_number": 2,
                    },
                )
                self.assertEqual(dup_clone_prod.status_code, 409)
                self.assertEqual(dup_clone_prod.json()["code"], ERR_CODE_CONFLICT)

                other_clone = client.post(
                    f"{API_V1_PREFIX}/stores/{store_id}/clone",
                    headers=h2,
                    json={"name": "Unauthorized Clone", "location": "Izmir"},
                )
                self.assertEqual(other_clone.status_code, 404)

                layout_prods = [p for sh in clone_layout.json()["shelves"] for p in sh["products"]]
                self.assertEqual(len(layout_prods), 0)

                # Templates CRUD and ownership isolation.
                tpl = client.post(
                    f"{API_V1_PREFIX}/templates",
                    headers=h1,
                    json={
                        "name": "Island Fridge",
                        "width": 4.0,
                        "height": 2.0,
                        "shape": "capsule",
                        "shelf_type": "island_fridge",
                        "color": "sky",
                        "icon": "bottle",
                    },
                )
                self.assertEqual(tpl.status_code, 201)
                tpl_id = tpl.json()["template_id"]

                other_del = client.delete(f"{API_V1_PREFIX}/templates/{tpl_id}", headers=h2)
                self.assertEqual(other_del.status_code, 404)
                self.assertEqual(other_del.json()["code"], ERR_CODE_NOT_FOUND)

                self.assertEqual(
                    client.get(f"{API_V1_PREFIX}/templates", headers=h1).json()["templates"][0][
                        "template_id"
                    ],
                    tpl_id,
                )
                self.assertEqual(
                    client.delete(f"{API_V1_PREFIX}/templates/{tpl_id}", headers=h1).status_code,
                    200,
                )

    def test_demo_phase7_1_edit_accounting_and_atomic_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            app = create_app(make_test_settings(db_path=str(Path(tmp_dir) / "demo_p7.db")))
            with TestClient(app) as client:
                demo = client.post(f"{API_V1_PREFIX}/demo/session")
                self.assertEqual(demo.status_code, 201)
                headers = {HEADER_DEMO_SESSION: demo.json()["session_id"]}

                # Failed batch layout (out-of-bounds) consumes 0 edits and rolls back.
                bad_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/demo-central/shelves/batch-layout",
                    headers=headers,
                    json={
                        "shelves": [
                            {
                                "shelf_number": 1,
                                "rect": {"x": 2.0, "y": 1.0, "width": 4.0, "height": 1.5},
                            },
                            {
                                "shelf_number": 2,
                                "rect": {"x": 18.0, "y": 4.0, "width": 4.0, "height": 1.5},
                            },
                        ]
                    },
                )
                self.assertEqual(bad_batch.status_code, 400)
                self.assertEqual(bad_batch.json()["code"], ERR_CODE_BOUNDARY)
                status_after_fail = client.get(f"{API_V1_PREFIX}/demo/session", headers=headers)
                self.assertEqual(status_after_fail.json()["remaining_edits"], DEMO_MAX_EDITS)

                # Valid batch layout moving 2 shelves consumes exactly 1 edit.
                good_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/demo-central/shelves/batch-layout",
                    headers=headers,
                    json={
                        "shelves": [
                            {
                                "shelf_number": 1,
                                "rect": {"x": 1.5, "y": 1.0, "width": 4.0, "height": 1.5},
                            },
                            {
                                "shelf_number": 2,
                                "rect": {"x": 1.5, "y": 4.0, "width": 4.0, "height": 1.5},
                            },
                        ]
                    },
                )
                self.assertEqual(good_batch.status_code, 200)
                self.assertEqual(
                    good_batch.json()["demo_status"]["remaining_edits"],
                    DEMO_MAX_EDITS - 1,
                )

                # Cloning store with shelves, fixtures, and products consumes exactly 1 edit.
                cloned = client.post(
                    f"{API_V1_PREFIX}/stores/demo-central/clone",
                    headers=headers,
                    json={"name": "Demo Clone", "location": "Izmir", "include_products": True},
                )
                self.assertEqual(cloned.status_code, 201)
                self.assertEqual(
                    cloned.json()["demo_status"]["remaining_edits"],
                    DEMO_MAX_EDITS - 2,
                )

                # Creating and deleting a demo template each consume 1 edit.
                tpl = client.post(
                    f"{API_V1_PREFIX}/templates",
                    headers=headers,
                    json={
                        "name": "Demo Preset",
                        "width": 2.5,
                        "height": 1.5,
                        "shape": "rectangle",
                        "shelf_type": "standard",
                        "color": "indigo",
                        "icon": "tag",
                    },
                )
                self.assertEqual(tpl.status_code, 201)
                self.assertEqual(tpl.json()["demo_status"]["remaining_edits"], DEMO_MAX_EDITS - 3)
                tpl_id = tpl.json()["template_id"]

                del_tpl = client.delete(
                    f"{API_V1_PREFIX}/templates/{tpl_id}",
                    headers=headers,
                )
                self.assertEqual(del_tpl.status_code, 200)
                self.assertEqual(
                    del_tpl.json()["demo_status"]["remaining_edits"],
                    DEMO_MAX_EDITS - 4,
                )

                # Adding, updating, and deleting a demo fixture each consume 1 edit.
                fix_add = client.post(
                    f"{API_V1_PREFIX}/stores/demo-central/fixtures",
                    headers=headers,
                    json={
                        "fixture_type": "checkout",
                        "label": "Express Till",
                        "rect": {"x": 14.0, "y": 11.0, "width": 3.0, "height": 1.5},
                        "open_side": "none",
                    },
                )
                self.assertEqual(fix_add.status_code, 201)
                self.assertEqual(
                    fix_add.json()["demo_status"]["remaining_edits"],
                    DEMO_MAX_EDITS - 5,
                )
                demo_fix_id = fix_add.json()["fixture_id"]

                fix_patch = client.patch(
                    f"{API_V1_PREFIX}/stores/demo-central/fixtures/{demo_fix_id}",
                    headers=headers,
                    json={
                        "label": "Express Till 2",
                        "rect": {"x": 14.5, "y": 11.0, "width": 3.0, "height": 1.5},
                    },
                )
                self.assertEqual(fix_patch.status_code, 200)
                self.assertEqual(fix_patch.json()["label"], "Express Till 2")
                self.assertEqual(
                    fix_patch.json()["demo_status"]["remaining_edits"],
                    DEMO_MAX_EDITS - 6,
                )

                fix_del = client.delete(
                    f"{API_V1_PREFIX}/stores/demo-central/fixtures/{demo_fix_id}",
                    headers=headers,
                )
                self.assertEqual(fix_del.status_code, 200)
                self.assertEqual(
                    fix_del.json()["demo_status"]["remaining_edits"],
                    DEMO_MAX_EDITS - 7,
                )

                for idx in range(DEMO_MAX_EDITS - 7):
                    step_resp = client.patch(
                        f"{API_V1_PREFIX}/stores/demo-central/shelves/batch-layout",
                        headers=headers,
                        json={
                            "shelves": [
                                {
                                    "shelf_number": 1,
                                    "rect": {"x": 1.5, "y": 1.0, "width": 4.0, "height": 1.5},
                                    "rotation": 0 if idx % 2 == 0 else 180,
                                }
                            ]
                        },
                    )
                    self.assertEqual(step_resp.status_code, 200)

                limit_batch = client.patch(
                    f"{API_V1_PREFIX}/stores/demo-central/shelves/batch-layout",
                    headers=headers,
                    json={
                        "shelves": [
                            {
                                "shelf_number": 1,
                                "rect": {"x": 1.0, "y": 1.0, "width": 4.0, "height": 1.5},
                            }
                        ]
                    },
                )
                self.assertEqual(limit_batch.status_code, 429)
                self.assertEqual(limit_batch.json()["code"], ERR_CODE_DEMO_LIMIT)

                limit_clone = client.post(
                    f"{API_V1_PREFIX}/stores/demo-central/clone",
                    headers=headers,
                    json={"name": "Blocked Clone", "location": "Izmir"},
                )
                self.assertEqual(limit_clone.status_code, 429)
                self.assertEqual(limit_clone.json()["code"], ERR_CODE_DEMO_LIMIT)
