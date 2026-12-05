"""
Testes de integração do repositório MongoDB.

Correm contra o servidor indicado em MONGODB_URI, numa base própria
(<MONGODB_TEST_DATABASE>, ou <MONGODB_DATABASE>_test por omissão. Os documentos de teste
são removidos no fim; a base não é apagada.

    python -m unittest tests.test_mongodb_repository -v
"""

import os
import unittest
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from pymongo.errors import DuplicateKeyError, OperationFailure, WriteError

from app.repositories.nosql.mongodb_repository import MAX_REPLIES, MongoDBRepository

load_dotenv()
TEST_DB = os.getenv("MONGODB_TEST_DATABASE") or (
    (os.getenv("MONGODB_DATABASE") or "smart_tourism") + "_test"
)


@unittest.skipUnless(os.getenv("MONGODB_URI"), "MONGODB_URI não definida")
class MongoDBRepositoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = MongoDBRepository(database_name=TEST_DB, create_indexes=False)
        try:
            cls.repo.ensure_schema_validation()
        except OperationFailure:
            # Sem o papel dbAdmin nesta base, o collMod (alterar o validador de uma collection
            # existente) é recusado. Como é a base de teste, recriam-se as collections:
            # criar uma collection com validador só precisa de permissões de escrita.
            for coll in (cls.repo._profiles, cls.repo._interactions,
                         cls.repo._reviews, cls.repo._pois):
                coll.drop()
            cls.repo.ensure_schema_validation()
        cls.repo.ensure_indexes()

    @classmethod
    def tearDownClass(cls):
        for coll in (
            cls.repo._profiles,
            cls.repo._interactions,
            cls.repo._reviews,
            cls.repo._pois,
        ):
            coll.delete_many({})
        cls.repo.close()

    def setUp(self):
        for coll in (
            self.repo._profiles,
            self.repo._interactions,
            self.repo._reviews,
            self.repo._pois,
        ):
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
        rid = self.repo.create_review(
            30, 42, "Vista fantástica!", rating=5, title="Top", tags=["vista"]
        )
        review = self.repo.get_review(rid)
        self.assertEqual(review["text"], "Vista fantástica!")
        self.assertEqual(review["review_id"], rid)
        # criar a review também fica no histórico
        self.assertEqual(self.repo.get_recent_interactions(30)[0]["event_type"], "review")

        self.assertFalse(self.repo.update_review(rid, user_id=31, text="hack"))  # não é o autor
        self.assertTrue(
            self.repo.update_review(rid, user_id=30, text="Vista incrível!", rating=4)
        )
        self.assertEqual(self.repo.get_review(rid)["text"], "Vista incrível!")
        self.assertEqual(self.repo.get_review(rid)["rating"], 4)

        self.assertFalse(self.repo.delete_review(rid, user_id=31))
        self.assertTrue(self.repo.delete_review(rid, user_id=30))
        self.assertIsNone(self.repo.get_review(rid))

    def test_one_review_per_user_per_poi(self):
        self.repo.create_review(32, 42, "Bom", rating=4)
        with self.assertRaises(DuplicateKeyError):
            self.repo.create_review(32, 42, "Outra vez", rating=2)

    def test_reviews_for_poi_sorted_and_paginated(self):
        for user in range(40, 45):
            self.repo.create_review(user, 50, f"review de {user}", rating=3)
        self.repo.create_review(40, 51, "outro POI", rating=5)

        page1 = self.repo.get_reviews_for_poi(50, limit=3)
        page2 = self.repo.get_reviews_for_poi(50, limit=3, before=page1[-1]["created_at"])
        self.assertEqual([r["user_id"] for r in page1 + page2], [44, 43, 42, 41, 40])
        self.assertEqual(self.repo.count_reviews_for_poi(50), 5)
        self.assertEqual(len(self.repo.get_reviews_by_user(40)), 2)
        self.assertEqual(self.repo.get_user_review_for_poi(41, 50)["text"], "review de 41")

    def test_poi_rating_summary_recent_subset_and_geojson(self):
        review_ids = []
        for user, rating in zip(range(100, 106), [1, 2, 3, 4, 5, 5]):
            review_ids.append(
                self.repo.create_review(user, 200, f"review de {user}", rating=rating)
            )

        summary = self.repo.get_poi_review_summary(200)
        self.assertEqual(summary["rating_summary"], {"average": 3.33, "count": 6, "sum": 20})
        self.assertEqual(summary["review_count"], 6)
        self.assertEqual(len(summary["recent_reviews"]), 5)

        self.assertTrue(self.repo.update_review(review_ids[0], 100, rating=5))
        summary = self.repo.get_poi_review_summary(200)
        self.assertEqual(summary["rating_summary"], {"average": 4.0, "count": 6, "sum": 24})

        self.assertTrue(self.repo.delete_review(review_ids[0], 100))
        summary = self.repo.get_poi_review_summary(200)
        self.assertEqual(summary["rating_summary"], {"average": 3.8, "count": 5, "sum": 19})
        self.assertEqual(summary["review_count"], 5)

        self.repo.upsert_poi_location(200, -8.61, 41.15)
        self.assertEqual(self.repo.get_poi_coordinates([200]), {200: (41.15, -8.61)})
        self.assertEqual(self.repo.find_pois_nearby(-8.61, 41.15)[0]["poi_id"], 200)
        self.assertEqual(self.repo.get_poi_review_summary(200)["rating_summary"], summary["rating_summary"])

    def test_subset_keeps_only_five_newest_reviews(self):
        """Padrão Subset: ao entrar a 6.ª review, a mais antiga sai de recent_reviews ($slice)."""
        base = datetime.now(timezone.utc)
        ids = [self.repo.create_review(300 + i, 400, f"review {i}", rating=(i % 5) + 1)
               for i in range(7)]
        poi = self.repo._pois.find_one({"poi_id": 400})
        recent_ids = [r["review_id"] for r in poi["recent_reviews"]]
        self.assertEqual(recent_ids, list(reversed(ids))[:5])   # 5 mais recentes, por ordem
        self.assertNotIn(ids[0], recent_ids)                      # as 2 mais antigas saíram
        self.assertNotIn(ids[1], recent_ids)
        # Padrão Computed: contagens e média mantidas com $inc, sem reler reviews
        self.assertEqual(poi["review_count"], 7)
        # notas 1, 2, 3, 4, 5, 1, 2 -> soma 18, média 18 / 7 = 2.57
        self.assertEqual(poi["rating_summary"], {"average": 2.57, "count": 7, "sum": 18})
        self.assertLessEqual(poi["recent_reviews"][0]["created_at"] - base, timedelta(minutes=5))
        # o histórico completo continua na collection reviews
        self.assertEqual(self.repo.count_reviews_for_poi(400), 7)

    def test_legacy_poi_without_sum_is_rebuilt_on_new_review(self):
        """Documentos antigos sem rating_summary.sum são reconstruídos a partir de reviews."""
        self.repo._pois.insert_one({"poi_id": 401, "rating_summary": {"average": None, "count": 0},
                                    "review_count": 0, "recent_reviews": []})
        self.repo._reviews.insert_one({
            "user_id": 320, "poi_id": 401, "rating": 2, "title": None, "text": "antiga",
            "tags": [], "language": "pt", "replies": [], "reply_count": 0,
            "created_at": datetime.now(timezone.utc) - timedelta(days=1),
            "updated_at": datetime.now(timezone.utc) - timedelta(days=1),
        })
        self.repo.create_review(321, 401, "nova", rating=5)
        poi = self.repo.get_poi_review_summary(401)
        self.assertEqual(poi["rating_summary"], {"average": 3.5, "count": 2, "sum": 7})
        self.assertEqual([r["text"] for r in poi["recent_reviews"]], ["nova", "antiga"])

        self.repo.create_review(322, 401, "outra", rating=5)   # agora já pelo caminho $inc
        self.assertEqual(self.repo.get_poi_review_summary(401)["rating_summary"],
                         {"average": 4.0, "count": 3, "sum": 12})

    def test_rating_only_review_is_polymorphic(self):
        """Polymorphic: avaliação só com estrelas (sem text) conta na média, não nos comentários."""
        self.repo.create_review(330, 410, "Muito bonito", rating=5)
        rid = self.repo.create_review(331, 410, None, rating=3)          # só estrelas
        self.repo.create_review(332, 410, "   ", rating=4)               # texto vazio = só estrelas

        doc = self.repo._reviews.find_one({"user_id": 331})
        self.assertNotIn("text", doc)
        poi = self.repo.get_poi_review_summary(410)
        self.assertEqual(poi["rating_summary"], {"average": 4.0, "count": 3, "sum": 12})
        self.assertEqual(poi["review_count"], 1)                            # 1 comentário
        self.assertEqual([r["text"] for r in poi["recent_reviews"]], ["Muito bonito"])
        self.assertEqual(len(self.repo.get_reviews_for_poi(410, with_text=True)), 1)
        self.assertEqual(len(self.repo.get_reviews_for_poi(410)), 3)

        # acrescentar um comentário a uma avaliação só com estrelas
        self.assertTrue(self.repo.update_review(rid, 331, text="Afinal gostei"))
        poi = self.repo.get_poi_review_summary(410)
        self.assertEqual(poi["review_count"], 2)
        self.assertIn("Afinal gostei", [r["text"] for r in poi["recent_reviews"]])

        # apagar o comentário (text="") volta a deixar só as estrelas
        self.assertTrue(self.repo.update_review(rid, 331, text=""))
        self.assertNotIn("text", self.repo._reviews.find_one({"user_id": 331}))
        self.assertEqual(self.repo.get_poi_review_summary(410)["review_count"], 1)

    def test_invalid_review_rating(self):
        with self.assertRaises(ValueError):
            self.repo.create_review(110, 210, "inválida", rating=0)

    def test_batch_refreshes_poi_review_summaries(self):
        self.repo.create_review(111, 211, "texto um", rating=5)
        self.repo.create_review(112, 211, "texto dois", rating=3)
        self.repo._pois.update_one(
            {"poi_id": 211},
            {"$set": {"rating_summary": {"average": 1.0, "count": 99}}},
        )

        self.assertEqual(self.repo.refresh_poi_review_summaries([211, 212]), 2)
        self.assertEqual(
            self.repo.get_poi_review_summary(211)["rating_summary"],
            {"average": 4.0, "count": 2, "sum": 8},
        )
        self.assertEqual(
            self.repo.get_poi_review_summary(212)["rating_summary"],
            {"average": None, "count": 0, "sum": 0},
        )

    def test_replies_are_capped(self):
        rid = self.repo.create_review(60, 70, "texto", rating=4)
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
        self.repo.create_review(80, 90, "texto", rating=4)
        self.repo.create_review(81, 90, "texto", rating=5)

        self.assertEqual(self.repo.delete_user_data(80), {"profiles": 1, "interactions": 2, "reviews": 1})
        self.assertEqual(self.repo.delete_poi_data(90), 1)
        self.assertEqual(self.repo.count_reviews_for_poi(90), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
