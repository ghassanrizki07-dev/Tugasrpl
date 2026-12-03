import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import app as app_module
from services.auth_service import AuthService
from services.database import Database, create_database_for_app
from services.persistent_store import PersistentStore
from services.recipe_service import RecipeService
from services.shopping_service import ShoppingService
from services.tracker_service import TrackerService


class TestPersistentStore(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "cookfit.db"
        self.database = Database(url=f"sqlite:///{database_path.as_posix()}")
        auth = AuthService(database=self.database)
        self.user_a = auth.register("persistent_a", "password")["id"]
        self.user_b = auth.register("persistent_b", "password")["id"]
        self.store = PersistentStore(self.database)
        self.tracker = TrackerService(persistent_store=self.store)
        self.shopping = ShoppingService(persistent_store=self.store)
        self.recipes = RecipeService(persistent_store=self.store)

    def tearDown(self):
        self.database.engine.dispose()
        self.temp_dir.cleanup()

    def test_daily_logs_persist_and_are_scoped_by_user(self):
        log_a = self.tracker.add_log(
            "Sup Ayam", 250, protein=20, user_id=self.user_a
        )
        log_b = self.tracker.add_log(
            "Salad", 120, protein=5, user_id=self.user_b
        )

        reopened_tracker = TrackerService(
            persistent_store=PersistentStore(self.database)
        )
        self.assertEqual(
            [entry["id"] for entry in reopened_tracker.get_logs(user_id=self.user_a)],
            [log_a["id"]],
        )
        self.assertEqual(
            [entry["id"] for entry in reopened_tracker.get_logs(user_id=self.user_b)],
            [log_b["id"]],
        )
        self.assertFalse(self.tracker.delete_log(log_b["id"], user_id=self.user_a))

        self.tracker.clear_logs(user_id=self.user_a)
        self.assertEqual(reopened_tracker.get_logs(user_id=self.user_a), [])
        self.assertEqual(len(reopened_tracker.get_logs(user_id=self.user_b)), 1)

    def test_shopping_items_and_clear_are_scoped_by_user(self):
        item_a = self.shopping.add_item("Tempe", user_id=self.user_a)
        item_b = self.shopping.add_item("Tempe", user_id=self.user_b)
        self.assertNotEqual(item_a["id"], item_b["id"])
        self.assertIsNone(self.shopping.toggle_item(item_a["id"], user_id=self.user_b))

        self.shopping.clear_all(user_id=self.user_a)
        self.assertEqual(self.shopping.get_items(user_id=self.user_a), [])
        self.assertEqual(len(self.shopping.get_items(user_id=self.user_b)), 1)

    def test_custom_ingredients_are_private_to_the_creating_user(self):
        ingredient = self.recipes.add_ingredient(
            "Jamur Tiram", "Sayuran & Bumbu", user_id=self.user_a
        )
        self.assertTrue(
            any(
                item["id"] == ingredient["id"]
                for items in self.recipes.get_all_ingredients(self.user_a).values()
                for item in items
            )
        )
        self.assertFalse(
            any(
                item["id"] == ingredient["id"]
                for items in self.recipes.get_all_ingredients(self.user_b).values()
                for item in items
            )
        )
        self.assertFalse(
            self.recipes.delete_ingredient(ingredient["id"], user_id=self.user_b)
        )

    def test_api_adds_persistent_custom_ingredient_and_returns_its_category(self):
        client = app_module.app.test_client()
        with patch.object(app_module, "recipe_service", self.recipes):
            with client.session_transaction() as session:
                session["user_id"] = self.user_a

            response = client.post(
                "/api/ingredients",
                json={
                    "name": "Jamur Uji API",
                    "category": "Sayuran & Bumbu",
                    "calories_per_100g": 35,
                },
            )

        self.assertEqual(response.status_code, 201)
        body = response.get_json()
        self.assertEqual(body["status"], "success")
        self.assertEqual(body["category"], "Sayuran & Bumbu")
        self.assertEqual(body["data"]["name"], "Jamur Uji API")

    def test_vercel_requires_a_postgresql_database_url(self):
        with patch.dict(os.environ, {"VERCEL": "1", "DATABASE_URL": ""}):
            with self.assertRaisesRegex(RuntimeError, "DATABASE_URL must be configured"):
                create_database_for_app()

        with patch.dict(
            os.environ,
            {"VERCEL": "1", "DATABASE_URL": "sqlite:///temporary.db"},
        ):
            with self.assertRaisesRegex(RuntimeError, "must point to a PostgreSQL"):
                create_database_for_app()


class TestPersistentStoreExtended(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "cookfit_ext.db"
        self.database = Database(url=f"sqlite:///{self.db_path.as_posix()}")
        self.auth = AuthService(database=self.database)
        self.user_a = self.auth.register("ext_user_a", "password123", "User A")["id"]
        self.user_b = self.auth.register("ext_user_b", "password123", "User B")["id"]
        self.store = PersistentStore(self.database)
        self.tracker = TrackerService(persistent_store=self.store)
        self.shopping = ShoppingService(persistent_store=self.store)
        self.recipes = RecipeService(persistent_store=self.store)

    def tearDown(self):
        self.database.engine.dispose()
        self.temp_dir.cleanup()

    def test_daily_logs_filtered_by_jakarta_calendar_date(self):
        """Log makan hanya menampilkan entri pada tanggal kalender Jakarta saat ini."""
        with patch("services.persistent_store.current_app_date", return_value=date(2026, 11, 25)):
            self.tracker.add_log("Sarapan Kemarin", 300, user_id=self.user_a)
        with patch("services.persistent_store.current_app_date", return_value=date(2026, 11, 26)):
            self.tracker.add_log("Makan Siang Hari Ini", 450, user_id=self.user_a)
            today_logs = self.tracker.get_logs(user_id=self.user_a)
        self.assertEqual([item["recipe_title"] for item in today_logs], ["Makan Siang Hari Ini"])

    def test_daily_logs_require_user_id_when_persistent(self):
        """Operasi tracker persisten menolak pemanggilan tanpa user_id."""
        with self.assertRaises(ValueError):
            self.tracker.add_log("Menu", 200)
        with self.assertRaises(ValueError):
            self.tracker.get_logs()
        with self.assertRaises(ValueError):
            self.tracker.delete_log(1)
        with self.assertRaises(ValueError):
            self.tracker.clear_logs()

    def test_daily_logs_summary_scoped_by_user(self):
        """Ringkasan harian hanya mengakumulasi log milik user terkait."""
        self.tracker.add_log("Ayam", 400, protein=30, user_id=self.user_a)
        self.tracker.add_log("Pizza", 900, protein=20, user_id=self.user_b)
        sum_a = self.tracker.get_summary(target_tdee=2000, user_id=self.user_a)
        self.assertEqual(sum_a["total_calories"], 400.0)
        self.assertEqual(sum_a["total_entries"], 1)

    def test_daily_logs_meal_type_filter_case_insensitive_in_db(self):
        """Filter jenis waktu makan bekerja case-insensitive pada persistent store."""
        self.tracker.add_log("Oatmeal", 250, meal_type="Sarapan", user_id=self.user_a)
        self.tracker.add_log("Nasi Ayam", 500, meal_type="Makan Siang", user_id=self.user_a)
        breakfast = self.tracker.get_logs(meal_type="sarapan", user_id=self.user_a)
        self.assertEqual(len(breakfast), 1)
        self.assertEqual(breakfast[0]["recipe_title"], "Oatmeal")

    def test_shopping_items_persist_across_service_restarts(self):
        """Daftar belanja tetap tersimpan saat instance service dibuat ulang."""
        self.shopping.add_item("Dada Ayam", "Protein", "500 gram", user_id=self.user_a)
        restarted = ShoppingService(persistent_store=PersistentStore(self.database))
        items = restarted.get_items(user_id=self.user_a)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["name"], "Dada Ayam")

    def test_shopping_items_deduplicate_per_user_without_cross_leak(self):
        """Agregasi item belanja sama tidak membocorkan jumlah ke akun lain."""
        self.shopping.add_item("Bawang Putih", "Bumbu", "3 siung", "Resep 1", user_id=self.user_a)
        updated = self.shopping.add_item("bawang putih", "Bumbu", "2 siung", "Resep 2", user_id=self.user_a)
        other = self.shopping.add_item("Bawang Putih", "Bumbu", "1 siung", "Resep 3", user_id=self.user_b)
        self.assertEqual(updated["count"], 2)
        self.assertEqual(other["count"], 1)

    def test_shopping_clear_completed_scoped_by_user(self):
        """Penghapusan item belanja selesai hanya memengaruhi user yang meminta."""
        a_item = self.shopping.add_item("Telur", user_id=self.user_a)
        b_item = self.shopping.add_item("Telur", user_id=self.user_b)
        self.shopping.toggle_item(a_item["id"], user_id=self.user_a)
        self.shopping.toggle_item(b_item["id"], user_id=self.user_b)
        removed = self.shopping.clear_completed(user_id=self.user_a)
        self.assertEqual(removed, 1)
        self.assertEqual(self.shopping.get_items(user_id=self.user_a), [])
        self.assertEqual(len(self.shopping.get_items(user_id=self.user_b)), 1)

    def test_shopping_delete_scoped_by_user(self):
        """User lain tidak dapat menghapus item belanja milik user A."""
        item_a = self.shopping.add_item("Tempe", user_id=self.user_a)
        self.assertFalse(self.shopping.delete_item(item_a["id"], user_id=self.user_b))
        self.assertTrue(self.shopping.delete_item(item_a["id"], user_id=self.user_a))

    def test_shopping_summary_scoped_by_user(self):
        """Ringkasan progres belanja dihitung terpisah per user."""
        item_a = self.shopping.add_item("Kangkung", "Sayuran", user_id=self.user_a)
        self.shopping.add_item("Bayam", "Sayuran", user_id=self.user_b)
        self.shopping.toggle_item(item_a["id"], user_id=self.user_a)
        self.assertEqual(self.shopping.get_summary(user_id=self.user_a)["completion_percentage"], 100.0)
        self.assertEqual(self.shopping.get_summary(user_id=self.user_b)["completion_percentage"], 0.0)

    def test_custom_ingredient_persists_across_service_restarts(self):
        """Bahan custom Pantry tetap tersedia setelah instance RecipeService dibuat ulang."""
        self.recipes.add_ingredient("Edamame Organik", "Protein & Daging", 120, user_id=self.user_a)
        restarted = RecipeService(persistent_store=PersistentStore(self.database))
        names = [item["name"] for items in restarted.get_all_ingredients(self.user_a).values() for item in items]
        self.assertIn("Edamame Organik", names)

    def test_hidden_default_ingredient_is_scoped_by_user(self):
        """Menghapus bahan bawaan hanya menyembunyikannya untuk user bersangkutan."""
        self.assertTrue(self.recipes.delete_ingredient(1, user_id=self.user_a))
        names_a = [item["name"] for items in self.recipes.get_all_ingredients(self.user_a).values() for item in items]
        names_b = [item["name"] for items in self.recipes.get_all_ingredients(self.user_b).values() for item in items]
        self.assertNotIn("Telur Ayam", names_a)
        self.assertIn("Telur Ayam", names_b)

    def test_readding_hidden_default_ingredient_restores_for_same_user(self):
        """Menambahkan kembali bahan bawaan yang dihapus memulihkan item untuk user tersebut."""
        self.recipes.delete_ingredient(1, user_id=self.user_a)
        restored = self.recipes.add_ingredient("Telur Ayam", "Protein & Daging", 155, user_id=self.user_a)
        self.assertEqual(restored["id"], 1)
        names_a = [item["name"] for items in self.recipes.get_all_ingredients(self.user_a).values() for item in items]
        self.assertIn("Telur Ayam", names_a)

    def test_optional_recipe_ingredient_persists_with_reserved_id(self):
        """Bahan opsional resep yang ditambahkan ke Pantry tetap memakai ID resep terreserved."""
        added = self.recipes.add_ingredient("Tuna Kaleng", "Sayuran & Bumbu", user_id=self.user_a)
        self.assertEqual(added["id"], 7)
        restarted = RecipeService(persistent_store=PersistentStore(self.database))
        ids_a = [item["id"] for items in restarted.get_all_ingredients(self.user_a).values() for item in items]
        self.assertIn(7, ids_a)

    def test_auth_account_persists_across_auth_service_restarts(self):
        """Akun yang diregistrasikan tetap dapat login setelah AuthService dibuat ulang."""
        reopened_db = Database(url=f"sqlite:///{self.db_path.as_posix()}")
        try:
            reopened_auth = AuthService(database=reopened_db)
            logged_in = reopened_auth.login("ext_user_a", "password123")
            self.assertEqual(logged_in["id"], self.user_a)
        finally:
            reopened_db.engine.dispose()

    def test_database_resolves_postgres_url_and_neon_database_url(self):
        """resolve_database_url mendukung POSTGRES_URL dan NEON_DATABASE_URL sebagai fallback DATABASE_URL."""
        from services.database import resolve_database_url

        self.assertEqual(
            resolve_database_url({"POSTGRES_URL": "postgres://user:pw@host/db"}),
            "postgres://user:pw@host/db",
        )
        self.assertEqual(
            resolve_database_url({"NEON_DATABASE_URL": "postgresql://user:pw@host/db"}),
            "postgresql://user:pw@host/db",
        )
        self.assertEqual(
            resolve_database_url({
                "DATABASE_URL": "postgresql://primary/db",
                "POSTGRES_URL": "postgresql://secondary/db",
            }),
            "postgresql://primary/db",
        )
