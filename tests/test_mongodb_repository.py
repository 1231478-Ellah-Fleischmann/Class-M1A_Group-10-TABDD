"""
Testes de integração do repositório MongoDB.

Correm contra o servidor indicado em MONGODB_URI, mas numa base de dados própria
(<MONGODB_DATABASE>_test), que é apagada no fim. Os dados reais não são tocados.

    python -m unittest tests.test_mongodb_repository -v
"""

import os
import unittest
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from pymongo.errors import DuplicateKeyError, WriteError

from app.repositories.nosql.mongodb_repository import MAX_REPLIES, MongoDBRepository

load_dotenv()
TEST_DB = (os.getenv("MONGODB_DATABASE") or "smart_tourism") + "_test"


@unittest.skipUnless(os.getenv("MONGODB_URI"), "MONGODB_URI não definida")
class MongoDBRepositoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = MongoDBRepository(database_name=TEST_DB, create_indexes=False)
        cls.repo._client.drop_database(TEST_DB)
        cls.repo.ensure_schema_validation()
        cls.repo.ensure_indexes()

    @classmethod
    def tearDownClass(cls):
        cls.repo._client.drop_database(TEST_DB)
        cls.repo.close()

    def setUp(self):
        for coll in (self.repo._profiles, self.repo._interactions, self.repo._reviews):
            coll.delete_many({})

    # ---------------------------------------------------------------- perfis

    def test_profile_upsert_and_update(self):
        self.repo.save_profile(1, ["museu", "praia"], "relaxed", "medium", ["walking"])
        profile = self.repo.get_profile(1)
        self.assertEqual(profile["interests"], ["museu", "praia"])
        self.assertNotIn("_id", profile)
        created = profile["created_at"]

        self.repo.save_profile(1, ["parque"], "adventure", "high", [])
        profile = self.repo.get_profile(1)
        self.assertEqual(profile["interests"], ["parque"])
        self.assertEqual(profile["created_at"], created)  # $setOnInsert não muda
        self.assertEqual(self.repo._profiles.count_documents({"user_id": 1}), 1)

    def test_interests_add_remove(self):
        self.repo.save_profile(2, ["museu"])
        self.assertTrue(self.repo.add_interest(2, "praia"))
        self.assertTrue(self.repo.add_interest(2, "praia"))  # $addToSet não duplica
        self.assertEqual(self.repo.get_profile(2)["interests"], ["museu", "praia"])
        self.repo.remove_interest(2, "museu")
        self.assertEqual(self.repo.get_profile(2)["interests"], ["praia"])
        self.assertFalse(self.repo.add_interest(999, "praia"))  # perfil inexistente

    def test_profile_schema_validation(self):
        with self.assertRaises(WriteError):
            self.repo.save_profile(3, ["museu"], budget_level="moderado")  # fora do enum

    def test_delete_profile(self):
        self.repo.save_profile(4, ["museu"])
        self.assertTrue(self.repo.delete_profile(4))
        self.assertIsNone(self.repo.get_profile(4))

    # ------------------------------------------------------------ interações

    def test_record_interaction_generates_unique_event_id(self):
        e1 = self.repo.record_search(10, "museus no Porto", result_poi_ids=[1, 2, 3])
        e2 = self.repo.record_view(10, 42, source="search")
        self.assertNotEqual(e1, e2)
        history = self.repo.get_recent_interactions(10)
        self.assertEqual([h["event_id"] for h in history], [e2, e1])
        self.assertEqual(history[1]["context"]["query"], "museus no Porto")

    def test_invalid_event_type(self):
        with self.assertRaises(ValueError):
            self.repo.record_interaction(10, "click", {})

    def test_history_pagination_and_filter(self):
        base = datetime.now(timezone.utc) - timedelta(hours=1)
        for i in range(25):
            etype = "view" if i % 2 else "search"
            ctx = {"poi_id": i + 1} if etype == "view" else {"query": f"q{i}"}
            self.repo.record_interaction(11, etype, ctx, timestamp=base + timedelta(minutes=i))

        page1 = self.repo.get_recent_interactions(11, limit=10)
        page2 = self.repo.get_recent_interactions(11, limit=10, before=page1[-1]["timestamp"])
        self.assertEqual(len(page1), 10)
        self.assertEqual(len(page2), 10)
        self.assertGreater(page1[-1]["timestamp"], page2[0]["timestamp"])

        views = self.repo.get_recent_interactions(11, limit=50, event_type="view")
        self.assertEqual(len(views), 12)
        self.assertEqual(self.repo.get_activity_summary(11), {"view": 12, "search": 13})

        with self.assertRaises(ValueError):
            self.repo.get_recent_interactions(11, limit=0)

    def test_recently_viewed_poi_ids_distinct(self):
        base = datetime.now(timezone.utc) - timedelta(hours=1)
        for i, poi in enumerate([5, 6, 5, 7]):
            self.repo.record_interaction(12, "view", {"poi_id": poi}, timestamp=base + timedelta(minutes=i))
        self.assertEqual(self.repo.get_recently_viewed_poi_ids(12), [7, 5, 6])

    def test_popularity_and_top_searches(self):
        for user in (20, 21, 22):
            self.repo.record_view(user, 100)
        self.repo.record_view(20, 100)
        self.repo.record_view(20, 101)
        old = datetime.now(timezone.utc) - timedelta(days=30)
        self.repo.record_interaction(23, "view", {"poi_id": 101}, timestamp=old)  # fora da janela

        top = self.repo.most_viewed_pois(days=7)
        self.assertEqual(top[0], {"poi_id": 100, "views": 4, "unique_users": 3})
        self.assertEqual(top[1]["views"], 1)

        for q in ("Praias calmas", "praias calmas", "museus"):
            self.repo.record_search(20, q)
        self.assertEqual(self.repo.top_searches()[0], {"query": "praias calmas", "count": 2})
        self.assertEqual(self.repo.get_recent_searches(20), ["museus", "praias calmas", "Praias calmas"])

    # ---------------------------------------------------------------- reviews

    def test_review_crud(self):
        rid = self.repo.create_review(30, 42, "Vista fantástica!", title="Top", tags=["vista"])
        review = self.repo.get_review(rid)
        self.assertEqual(review["text"], "Vista fantástica!")
        self.assertEqual(review["review_id"], rid)
        # criar a review também fica no histórico
        self.assertEqual(self.repo.get_recent_interactions(30)[0]["event_type"], "review")

        self.assertFalse(self.repo.update_review(rid, user_id=31, text="hack"))  # não é o autor
        self.assertTrue(self.repo.update_review(rid, user_id=30, text="Vista incrível!"))
        self.assertEqual(self.repo.get_review(rid)["text"], "Vista incrível!")

        self.assertFalse(self.repo.delete_review(rid, user_id=31))
        self.assertTrue(self.repo.delete_review(rid, user_id=30))
        self.assertIsNone(self.repo.get_review(rid))

    def test_one_review_per_user_per_poi(self):
        self.repo.create_review(32, 42, "Bom")
        with self.assertRaises(DuplicateKeyError):
            self.repo.create_review(32, 42, "Outra vez")

    def test_reviews_for_poi_sorted_and_paginated(self):
        for user in range(40, 45):
            self.repo.create_review(user, 50, f"review de {user}")
        self.repo.create_review(40, 51, "outro POI")

        page1 = self.repo.get_reviews_for_poi(50, limit=3)
        page2 = self.repo.get_reviews_for_poi(50, limit=3, before=page1[-1]["created_at"])
        self.assertEqual([r["user_id"] for r in page1 + page2], [44, 43, 42, 41, 40])
        self.assertEqual(self.repo.count_reviews_for_poi(50), 5)
        self.assertEqual(len(self.repo.get_reviews_by_user(40)), 2)
        self.assertEqual(self.repo.get_user_review_for_poi(41, 50)["text"], "review de 41")

    def test_replies_are_capped(self):
        rid = self.repo.create_review(60, 70, "texto")
        self.assertTrue(self.repo.add_reply(rid, 61, "concordo"))
        self.repo._reviews.update_one({}, {"$set": {"reply_count": MAX_REPLIES}})
        self.assertFalse(self.repo.add_reply(rid, 62, "já não cabe"))
        self.assertEqual(len(self.repo.get_review(rid)["replies"]), 1)

    def test_invalid_review_id(self):
        with self.assertRaises(ValueError):
            self.repo.get_review("nao-e-um-objectid")

    # ------------------------------------------------- consistência entre bases

    def test_delete_user_and_poi_data(self):
        self.repo.save_profile(80, ["museu"])
        self.repo.record_view(80, 90)
        self.repo.create_review(80, 90, "texto")
        self.repo.create_review(81, 90, "texto")

        self.assertEqual(self.repo.delete_user_data(80), {"profiles": 1, "interactions": 2, "reviews": 1})
        self.assertEqual(self.repo.delete_poi_data(90), 1)
        self.assertEqual(self.repo.count_reviews_for_poi(90), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
