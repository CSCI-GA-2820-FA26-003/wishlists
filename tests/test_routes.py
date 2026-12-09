######################################################################
# Copyright 2016, 2024 John J. Rofrano. All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
######################################################################

"""
Wishlist API Service Test Suite
"""

# pylint: disable=duplicate-code
import os
import logging
from unittest import TestCase
from unittest.mock import patch
from wsgi import app
from service.common import status
from service.models import db, Wishlist, Item
from .factories import WishlistFactory, ItemFactory

DATABASE_URI = os.getenv(
    "DATABASE_URI", "postgresql+psycopg://postgres:postgres@localhost:5432/testdb"
)

# One more than the largest value a PostgreSQL INTEGER column can hold
TOO_BIG = 2147483648


######################################################################
#  T E S T   C A S E S
######################################################################
# pylint: disable=too-many-public-methods
class TestWishlistService(TestCase):
    """REST API Server Tests"""

    @classmethod
    def setUpClass(cls):
        """Run once before all tests"""
        app.config["TESTING"] = True
        app.config["DEBUG"] = False
        # Set up the test database
        app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URI
        app.logger.setLevel(logging.CRITICAL)
        app.app_context().push()

    @classmethod
    def tearDownClass(cls):
        """Run once after all tests"""
        db.session.close()

    def setUp(self):
        """Runs before each test"""
        self.client = app.test_client()
        db.session.query(Item).delete()
        db.session.query(Wishlist).delete()  # clean up the last tests
        db.session.commit()

    def tearDown(self):
        """This runs after each test"""
        db.session.remove()

    ######################################################################
    #  P L A C E   T E S T   C A S E S   H E R E
    ######################################################################

    def test_index(self):
        """It should serve the admin web page from the home page"""
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("text/html", resp.content_type)
        self.assertIn(b"Wishlist Admin", resp.data)

    def test_health(self):
        """It should report application health as JSON."""
        resp = self.client.get("/health", headers={"Content-Type": "application/json"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content_type, "application/json")
        self.assertEqual(resp.get_json(), {"status": "OK"})

    def test_health_without_content_type(self):
        """It should report application health without a Content-Type header."""
        resp = self.client.get("/health")
        self.assertNotIn("Content-Type", resp.request.headers)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content_type, "application/json")
        self.assertEqual(resp.get_json(), {"status": "OK"})

    def test_health_without_database(self):
        """It should report application health without accessing the database."""
        with patch.object(db.engine, "connect", side_effect=AssertionError("Database accessed")) as connect:
            resp = self.client.get("/health")
        connect.assert_not_called()
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json(), {"status": "OK"})

    def test_request_after_the_database_closed_its_connections(self):
        """It should answer the first request after the database closed its connections"""
        db.session.remove()
        db.engine.dispose()  # start with an empty connection pool
        with db.engine.connect() as connection:
            pooled = connection.connection.dbapi_connection
        # The pool now holds that one connection. Closing it underneath the
        # pool is what a database restart does to it.
        pooled.close()
        resp = self.client.get("/api/wishlists")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json(), [])

    ######################################################################
    #  A P I   P R E F I X   A N D   D O C U M E N T A T I O N
    ######################################################################

    def test_old_paths_are_not_found(self):
        """It should return 404 on the paths the API had before it moved under /api"""
        wishlist = WishlistFactory()
        wishlist.create()
        for path in ("/wishlists", f"/wishlists/{wishlist.id}", f"/wishlists/{wishlist.id}/items"):
            with self.subTest(path=path):
                resp = self.client.get(path)
                self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
                self.assertEqual(resp.content_type, "application/json")

    def test_api_docs_page(self):
        """It should serve the Swagger documentation page at /apidocs/"""
        resp = self.client.get("/apidocs/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("text/html", resp.content_type)
        self.assertIn(b"swagger-ui", resp.data)
        self.assertIn(b"/api/swagger.json", resp.data)

    def test_swagger_document_lists_every_endpoint(self):
        """It should describe every endpoint of the API under /api"""
        resp = self.client.get("/api/swagger.json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        document = resp.get_json()
        self.assertEqual(document["basePath"], "/api")
        self.assertEqual(
            sorted(document["paths"]),
            [
                "/wishlists",
                "/wishlists/{wishlist_id}",
                "/wishlists/{wishlist_id}/items",
                "/wishlists/{wishlist_id}/items/{item_id}",
                "/wishlists/{wishlist_id}/items/{item_id}/purchase",
            ],
        )

    def test_create_wishlist(self):
        """It should save a new empty wishlist."""
        data = {"name": "Birthday", "customer_id": 123}

        response = self.client.post("/api/wishlists", json=data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.is_json)
        wishlist = response.get_json()
        self.assertIsInstance(wishlist["id"], int)
        self.assertEqual(wishlist["name"], data["name"])
        self.assertEqual(wishlist["customer_id"], data["customer_id"])
        self.assertEqual(wishlist["items"], [])
        self.assertEqual(
            response.headers["Location"],
            f"http://localhost/api/wishlists/{wishlist['id']}",
        )

        db.session.expire_all()
        saved = Wishlist.find(wishlist["id"])
        self.assertIsNotNone(saved)
        self.assertEqual(saved.name, data["name"])
        self.assertEqual(saved.customer_id, data["customer_id"])
        self.assertEqual(list(saved.items), [])
        self.assertEqual(len(Wishlist.all()), 1)

    def test_create_wishlist_with_empty_items(self):
        """It should accept an explicitly empty item list."""
        data = {"name": "Birthday", "customer_id": 123, "items": []}

        response = self.client.post("/api/wishlists", json=data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.get_json()["items"], [])
        saved = Wishlist.find(response.get_json()["id"])
        self.assertEqual(list(saved.items), [])

    def test_create_wishlists_with_duplicate_names(self):
        """It should allow a customer to create wishlists with the same name."""
        data = {"name": "Birthday", "customer_id": 123}

        first = self.client.post("/api/wishlists", json=data)
        second = self.client.post("/api/wishlists", json=data)

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(first.get_json()["id"], second.get_json()["id"])
        self.assertEqual(len(Wishlist.all()), 2)

    def test_create_wishlist_ignores_submitted_id(self):
        """It should use a database-generated ID."""
        data = {"id": -1, "name": "Birthday", "customer_id": 123}

        response = self.client.post("/api/wishlists", json=data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertGreater(response.get_json()["id"], 0)
        self.assertIsNotNone(Wishlist.find(response.get_json()["id"]))

    def test_create_wishlist_missing_name(self):
        """It should reject a wishlist without a name."""
        response = self.client.post("/api/wishlists", json={"customer_id": 123})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(response.is_json)
        self.assertTrue(response.get_json()["message"])
        self.assertEqual(len(Wishlist.all()), 0)

    def test_create_wishlist_invalid_name(self):
        """It should reject empty, whitespace-only, and non-string names."""
        for name in ("", " \t\n", 123, None):
            with self.subTest(name=name):
                response = self.client.post(
                    "/api/wishlists", json={"name": name, "customer_id": 123}
                )

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertTrue(response.is_json)
                self.assertTrue(response.get_json()["message"])
                self.assertEqual(len(Wishlist.all()), 0)

    def test_create_wishlist_name_length(self):
        """It should accept a 63 character name and reject a 64 character one."""
        response = self.client.post(
            "/api/wishlists", json={"name": "x" * 63, "customer_id": 123}
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.get_json()["name"], "x" * 63)

        response = self.client.post(
            "/api/wishlists", json={"name": "x" * 64, "customer_id": 123}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(response.is_json)
        self.assertIn("63", response.get_json()["message"])
        self.assertEqual(len(Wishlist.all()), 1)

    def test_create_wishlist_missing_customer_id(self):
        """It should reject a wishlist without a customer ID."""
        response = self.client.post("/api/wishlists", json={"name": "Birthday"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(response.is_json)
        self.assertTrue(response.get_json()["message"])
        self.assertEqual(len(Wishlist.all()), 0)

    def test_create_wishlist_invalid_customer_id(self):
        """It should reject a customer ID that is not an integer."""
        response = self.client.post(
            "/api/wishlists", json={"name": "Birthday", "customer_id": "abc"}
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(response.is_json)
        self.assertTrue(response.get_json()["message"])
        self.assertEqual(len(Wishlist.all()), 0)

    def test_create_wishlist_unsupported_media_type(self):
        """It should reject plain text without saving a wishlist."""
        response = self.client.post(
            "/api/wishlists", data="not json", content_type="text/plain"
        )

        self.assertEqual(response.status_code, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)
        self.assertTrue(response.is_json)
        self.assertTrue(response.get_json()["message"])
        self.assertEqual(len(Wishlist.all()), 0)

    def test_create_wishlist_with_items(self):
        """It should reject items when creating a wishlist."""
        data = {"name": "Birthday", "customer_id": 123, "items": [{"product_id": 1}]}

        response = self.client.post("/api/wishlists", json=data)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(response.is_json)
        self.assertTrue(response.get_json()["message"])
        self.assertEqual(len(Wishlist.all()), 0)

    # read a wishlist

    def test_get_wishlist(self):
        """It should Read a single Wishlist with its Items"""
        wishlist = WishlistFactory()
        item = ItemFactory(wishlist=wishlist)
        wishlist.create()
        resp = self.client.get(f"/api/wishlists/{wishlist.id}")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.get_json()
        self.assertEqual(data["id"], wishlist.id)
        self.assertEqual(data["name"], wishlist.name)
        self.assertEqual(data["customer_id"], wishlist.customer_id)
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["product_id"], item.product_id)

    def test_get_wishlist_not_found(self):
        """It should not Read a Wishlist that does not exist"""
        resp = self.client.get("/api/wishlists/0")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        data = resp.get_json()
        self.assertIn("was not found", data["message"])

    # update a wishlist

    def test_update_wishlist(self):
        """It should Update an existing Wishlist"""
        wishlist = WishlistFactory(name="Birthdays")
        wishlist.create()
        new_data = {"name": "2026 Birthday Wishlist", "customer_id": 123}
        resp = self.client.put(f"/api/wishlists/{wishlist.id}", json=new_data)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.get_json()
        self.assertEqual(data["id"], wishlist.id)
        self.assertEqual(data["name"], "2026 Birthday Wishlist")
        self.assertEqual(data["customer_id"], 123)
        resp = self.client.get(f"/api/wishlists/{wishlist.id}")
        self.assertEqual(resp.get_json()["name"], "2026 Birthday Wishlist")

    def test_update_wishlist_keeps_url_id(self):
        """It should ignore an id in the body when Updating a Wishlist"""
        wishlist = WishlistFactory()
        wishlist.create()
        new_data = {"id": wishlist.id + 1000, "name": "renamed", "customer_id": 1}
        resp = self.client.put(f"/api/wishlists/{wishlist.id}", json=new_data)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json()["id"], wishlist.id)

    def test_update_wishlist_does_not_duplicate_items(self):
        """It should not add Items again when Updating a Wishlist"""
        wishlist = WishlistFactory()
        ItemFactory(wishlist=wishlist)
        wishlist.create()
        new_data = wishlist.serialize()
        new_data["name"] = "renamed"
        resp = self.client.put(f"/api/wishlists/{wishlist.id}", json=new_data)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.get_json()
        self.assertEqual(data["name"], "renamed")
        self.assertEqual(len(data["items"]), 1)

    def test_update_wishlist_not_found(self):
        """It should not Update a Wishlist that does not exist"""
        new_data = {"name": "nothing", "customer_id": 1}
        resp = self.client.put("/api/wishlists/0", json=new_data)
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_update_wishlist_missing_name(self):
        """It should not Update a Wishlist without a name"""
        wishlist = WishlistFactory()
        wishlist.create()
        resp = self.client.put(f"/api/wishlists/{wishlist.id}", json={"customer_id": 1})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_update_wishlist_bad_customer_id(self):
        """It should not Update a Wishlist with a bad customer_id"""
        wishlist = WishlistFactory()
        wishlist.create()
        new_data = {"name": "renamed", "customer_id": "abc"}
        resp = self.client.put(f"/api/wishlists/{wishlist.id}", json=new_data)
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_update_wishlist_name_length(self):
        """It should accept a 63 character name and reject a 64 character one."""
        wishlist = WishlistFactory(name="Birthday")
        wishlist.create()
        url = f"/api/wishlists/{wishlist.id}"

        resp = self.client.put(url, json={"name": "x" * 64, "customer_id": 1})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(resp.is_json)
        self.assertEqual(self.client.get(url).get_json()["name"], "Birthday")

        resp = self.client.put(url, json={"name": "x" * 63, "customer_id": 1})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(url).get_json()["name"], "x" * 63)

    def test_update_wishlist_not_a_dict(self):
        """It should not Update a Wishlist when the body is not an object"""
        wishlist = WishlistFactory()
        wishlist.create()
        resp = self.client.put(f"/api/wishlists/{wishlist.id}", json=["renamed", 1])
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_update_wishlist_unsupported_media_type(self):
        """It should not Update a Wishlist with the wrong Content-Type"""
        wishlist = WishlistFactory()
        wishlist.create()
        resp = self.client.put(
            f"/api/wishlists/{wishlist.id}", data="hello", content_type="text/plain"
        )
        self.assertEqual(resp.status_code, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)

    def test_delete_wishlist(self):
        """It should delete only the requested wishlist and return no content"""
        wishlist = WishlistFactory()
        wishlist.create()
        other = WishlistFactory()
        other.create()
        wishlist_id = wishlist.id
        other_id = other.id

        resp = self.client.delete(f"/api/wishlists/{wishlist_id}")

        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")
        db.session.remove()
        self.assertIsNone(Wishlist.find(wishlist_id))
        self.assertIsNotNone(Wishlist.find(other_id))

    def test_delete_wishlist_not_found(self):
        """It should return no content when the wishlist does not exist"""
        self.assertIsNone(Wishlist.find(1))

        resp = self.client.delete("/api/wishlists/1")

        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")

    def test_list_wishlists(self):
        """It should return all wishlists as a JSON array"""
        wishlists = WishlistFactory.create_batch(3)
        for wishlist in wishlists:
            wishlist.create()

        resp = self.client.get("/api/wishlists")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.mimetype, "application/json")
        data = resp.get_json()
        self.assertIsInstance(data, list)
        self.assertCountEqual(data, [wishlist.serialize() for wishlist in wishlists])

    def test_list_wishlists_keeps_id_order(self):
        """It should return all wishlists in id order after the first one is updated"""
        ids = []
        for _ in range(2):
            wishlist = WishlistFactory()
            wishlist.create()
            ids.append(wishlist.id)
        resp = self.client.put(f"/api/wishlists/{ids[0]}", json={"name": "Updated name", "customer_id": 1})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        resp = self.client.get("/api/wishlists")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual([wishlist["id"] for wishlist in resp.get_json()], ids)

    def test_list_wishlists_empty(self):
        """It should return an empty JSON array when no wishlists exist"""
        resp = self.client.get("/api/wishlists")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.mimetype, "application/json")
        self.assertEqual(resp.get_json(), [])

    def test_query_wishlists_by_customer_id(self):
        """It should return only the wishlists of the given customer"""
        mine = WishlistFactory.create_batch(2, customer_id=1)
        other = WishlistFactory(customer_id=2)
        for wishlist in mine + [other]:
            wishlist.create()

        resp = self.client.get("/api/wishlists", query_string={"customer_id": 1})

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertCountEqual(resp.get_json(), [wishlist.serialize() for wishlist in mine])

    def test_query_wishlists_by_customer_id_no_match(self):
        """It should return an empty list when the customer has no wishlists"""
        WishlistFactory(customer_id=1).create()

        resp = self.client.get("/api/wishlists", query_string={"customer_id": 99})

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json(), [])

    def test_query_wishlists_by_name(self):
        """It should return only the wishlists with the given name"""
        WishlistFactory(name="Birthday", customer_id=1).create()
        WishlistFactory(name="Birthday", customer_id=2).create()
        WishlistFactory(name="Holiday", customer_id=1).create()

        resp = self.client.get("/api/wishlists", query_string={"name": "Birthday"})

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.get_json()
        self.assertEqual(len(data), 2)
        for wishlist in data:
            self.assertEqual(wishlist["name"], "Birthday")

    def test_query_wishlists_customer_id_wins_over_name(self):
        """It should filter by customer_id and ignore name when both are given"""
        WishlistFactory(name="Birthday", customer_id=1).create()
        WishlistFactory(name="Holiday", customer_id=1).create()
        WishlistFactory(name="Birthday", customer_id=2).create()

        resp = self.client.get("/api/wishlists", query_string={"customer_id": 1, "name": "Birthday"})

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.get_json()
        self.assertEqual(len(data), 2)
        for wishlist in data:
            self.assertEqual(wishlist["customer_id"], 1)

    def test_query_wishlists_bad_customer_id(self):
        """It should return a JSON 400 when customer_id is not an integer"""
        for bad_value in ["abc", "1.5", ""]:
            resp = self.client.get("/api/wishlists", query_string={"customer_id": bad_value})

            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(resp.mimetype, "application/json")

    # values the database refuses

    def test_get_wishlist_id_out_of_range(self):
        """It should return 404, not 500, for an out of range id"""
        for big_id in [TOO_BIG, 99999999999999999999]:
            resp = self.client.get(f"/api/wishlists/{big_id}")
            self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
            self.assertIn("was not found", resp.get_json()["message"])

    def test_update_wishlist_id_out_of_range(self):
        """It should return 404, not 500, when updating an out of range id"""
        new_data = {"name": "nothing", "customer_id": 1}
        resp = self.client.put(f"/api/wishlists/{TOO_BIG}", json=new_data)
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_wishlist_id_out_of_range(self):
        """It should return no content, not 500, for an out of range id"""
        resp = self.client.delete(f"/api/wishlists/{TOO_BIG}")
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")

    def test_create_wishlist_customer_id_out_of_range(self):
        """It should reject an out of range customer ID with a clear message."""
        data = {"name": "Birthday", "customer_id": TOO_BIG}
        resp = self.client.post("/api/wishlists", json=data)
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        message = resp.get_json()["message"]
        self.assertEqual(message, "Invalid Wishlist: customer_id is out of range")
        self.assertEqual(len(Wishlist.all()), 0)

    def test_update_wishlist_customer_id_out_of_range(self):
        """It should not Update a Wishlist with an out of range customer_id"""
        wishlist = WishlistFactory(customer_id=1)
        wishlist.create()
        url = f"/api/wishlists/{wishlist.id}"
        data = {"name": "renamed", "customer_id": TOO_BIG}
        resp = self.client.put(url, json=data)
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        message = resp.get_json()["message"]
        self.assertEqual(message, "Invalid Wishlist: customer_id is out of range")
        self.assertEqual(self.client.get(url).get_json()["customer_id"], 1)

    def test_query_wishlists_customer_id_out_of_range(self):
        """It should return an empty list for an out of range customer_id"""
        WishlistFactory(customer_id=1).create()
        for big_id in [TOO_BIG, 99999999999999999999]:
            resp = self.client.get("/api/wishlists", query_string={"customer_id": big_id})
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertEqual(resp.get_json(), [])

    def test_query_wishlists_name_with_nul_character(self):
        """It should return an empty list for a name that can never be saved"""
        WishlistFactory(name="Birthday").create()
        resp = self.client.get("/api/wishlists", query_string={"name": "Birth\x00day"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json(), [])

    def test_create_wishlist_database_error_hides_the_details(self):
        """It should not show the database's own error when it refuses a value."""
        data = {"name": "Birth\x00day", "customer_id": 123}
        resp = self.client.post("/api/wishlists", json=data)
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.get_json()["message"], "The record could not be saved")
        self.assertEqual(len(Wishlist.all()), 0)
