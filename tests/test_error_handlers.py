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
JSON Error Handler Test Suite
"""

import logging
import os
from unittest import TestCase
from unittest.mock import patch
from flask import request
from werkzeug.exceptions import BadRequest, ServiceUnavailable, UnsupportedMediaType
from wsgi import app
from service.common import status
from service.models import DataValidationError
from service.routes import check_content_type

DATABASE_URI = os.getenv(
    "DATABASE_URI", "postgresql+psycopg://postgres:postgres@localhost:5432/testdb"
)


######################################################################
#  E R R O R   H A N D L E R   T E S T   C A S E S
######################################################################
class TestErrorHandlers(TestCase):
    """Tests that every error is returned as consistent JSON"""

    @classmethod
    def setUpClass(cls):
        """Run once before all tests"""
        app.config["TESTING"] = True
        app.config["DEBUG"] = False
        app.logger.setLevel(logging.CRITICAL)

    def setUp(self):
        """Runs before each test"""
        self.client = app.test_client()

    def assert_json_error(self, resp, code, error):
        """Asserts that resp is a JSON error with the expected status and title"""
        self.assertEqual(resp.status_code, code)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertEqual(data["status"], code)
        self.assertEqual(data["error"], error)
        self.assertIn("message", data)
        return data

    @staticmethod
    def handle(exception):
        """Runs an exception through the registered error handlers"""
        return app.make_response(app.handle_user_exception(exception))

    ######################################################################
    #  4 0 0   B A D   R E Q U E S T
    ######################################################################

    def test_bad_request_invalid_json(self):
        """It should return a JSON 400 when the body is not valid JSON"""
        with app.test_request_context(
            "/", method="POST", data="{not valid json", content_type="application/json"
        ):
            with self.assertRaises(BadRequest) as context:
                request.get_json()
            resp = self.handle(context.exception)
        self.assert_json_error(resp, status.HTTP_400_BAD_REQUEST, "Bad Request")

    def test_data_validation_error(self):
        """It should return a JSON 400 for a DataValidationError"""
        with app.test_request_context("/"):
            resp = self.handle(DataValidationError("Invalid Wishlist: missing name"))
        data = self.assert_json_error(resp, status.HTTP_400_BAD_REQUEST, "Bad Request")
        self.assertIn("missing name", data["message"])

    ######################################################################
    #  4 0 4   N O T   F O U N D
    ######################################################################

    def test_not_found(self):
        """It should return a JSON 404 for an unknown URL"""
        resp = self.client.get("/no-such-resource")
        self.assert_json_error(resp, status.HTTP_404_NOT_FOUND, "Not Found")

    ######################################################################
    #  4 0 5   M E T H O D   N O T   A L L O W E D
    ######################################################################

    def test_method_not_allowed(self):
        """It should return a JSON 405 with an Allow header"""
        resp = self.client.post("/")
        self.assert_json_error(
            resp, status.HTTP_405_METHOD_NOT_ALLOWED, "Method Not Allowed"
        )
        self.assertIn("GET", resp.headers["Allow"])

    ######################################################################
    #  4 1 5   U N S U P P O R T E D   M E D I A   T Y P E
    ######################################################################

    def test_wrong_content_type(self):
        """It should return a JSON 415 when Content-Type is not application/json"""
        with app.test_request_context(
            "/", method="POST", data="hello", content_type="text/plain"
        ):
            with self.assertRaises(UnsupportedMediaType) as context:
                check_content_type("application/json")
            resp = self.handle(context.exception)
        data = self.assert_json_error(
            resp, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Unsupported Media Type"
        )
        self.assertIn("Content-Type must be application/json", data["message"])

    def test_missing_content_type(self):
        """It should return a JSON 415 when there is no Content-Type"""
        with app.test_request_context("/", method="POST"):
            with self.assertRaises(UnsupportedMediaType) as context:
                check_content_type("application/json")
            resp = self.handle(context.exception)
        self.assert_json_error(
            resp, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Unsupported Media Type"
        )

    def test_correct_content_type(self):
        """It should accept application/json, including a charset parameter"""
        for content_type in ["application/json", "application/json; charset=utf-8"]:
            with app.test_request_context(
                "/", method="POST", data="{}", content_type=content_type
            ):
                self.assertIsNone(check_content_type("application/json"))

    ######################################################################
    #  5 0 0   I N T E R N A L   S E R V E R   E R R O R
    ######################################################################

    def test_internal_server_error(self):
        """It should return a JSON 500 without leaking internal details"""
        with patch.dict(app.config, {"PROPAGATE_EXCEPTIONS": False}):
            with patch(
                "service.routes.jsonify",
                side_effect=RuntimeError("secret database password"),
            ):
                resp = self.client.get("/health")
        data = self.assert_json_error(
            resp, status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal Server Error"
        )
        self.assertEqual(data["message"], "Something went wrong")
        body = resp.get_data(as_text=True)
        self.assertNotIn("secret", body)
        self.assertNotIn("Traceback", body)
        self.assertNotIn("RuntimeError", body)

    ######################################################################
    #  T H E   S A M E   E R R O R S   F R O M   T H E   A P I
    ######################################################################

    def test_api_not_found(self):
        """It should return a JSON 404 from /api itself, which has no page"""
        resp = self.client.get("/api")
        self.assert_json_error(resp, status.HTTP_404_NOT_FOUND, "Not Found")

    def test_api_method_not_allowed(self):
        """It should return a JSON 405 with an Allow header from an API route"""
        resp = self.client.patch("/api/wishlists")
        self.assert_json_error(
            resp, status.HTTP_405_METHOD_NOT_ALLOWED, "Method Not Allowed"
        )
        self.assertIn("GET", resp.headers["Allow"])
        self.assertIn("POST", resp.headers["Allow"])

    def test_api_wrong_content_type(self):
        """It should return a JSON 415 from an API route"""
        resp = self.client.post(
            "/api/wishlists", data="hello", content_type="text/plain"
        )
        data = self.assert_json_error(
            resp, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Unsupported Media Type"
        )
        self.assertIn("Content-Type must be application/json", data["message"])

    def test_api_invalid_json(self):
        """It should return a JSON 400 from an API route for a body that is not JSON"""
        resp = self.client.post(
            "/api/wishlists", data="{not valid json", content_type="application/json"
        )
        self.assert_json_error(resp, status.HTTP_400_BAD_REQUEST, "Bad Request")

    def test_api_data_validation_error(self):
        """It should return a JSON 400 from an API route for data the model rejects"""
        resp = self.client.post("/api/wishlists", json={"customer_id": 123})
        data = self.assert_json_error(resp, status.HTTP_400_BAD_REQUEST, "Bad Request")
        self.assertIn("name", data["message"])

    def test_api_internal_server_error(self):
        """It should return a JSON 500 from an API route without leaking details"""
        with patch.dict(app.config, {"PROPAGATE_EXCEPTIONS": False}):
            with patch(
                "service.routes.Wishlist.all",
                side_effect=RuntimeError("secret database password"),
            ):
                resp = self.client.get("/api/wishlists")
        data = self.assert_json_error(
            resp, status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal Server Error"
        )
        self.assertEqual(data["message"], "Something went wrong")
        self.assertNotIn("secret", resp.get_data(as_text=True))

    def test_server_error_from_abort(self):
        """It should hide the message of any 5xx HTTP error behind the generic one"""
        with app.test_request_context("/"):
            resp = self.handle(ServiceUnavailable("database host db-7 is down"))
        data = self.assert_json_error(
            resp, status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal Server Error"
        )
        self.assertEqual(data["message"], "Something went wrong")

    def test_server_error_is_logged(self):
        """It should write the real cause of a 500 to the log"""
        app.logger.setLevel(logging.ERROR)
        try:
            with patch.dict(app.config, {"PROPAGATE_EXCEPTIONS": False}):
                with patch(
                    "service.routes.Wishlist.all",
                    side_effect=RuntimeError("secret database password"),
                ):
                    with self.assertLogs(app.logger, level="ERROR") as logs:
                        resp = self.client.get("/api/wishlists")
        finally:
            app.logger.setLevel(logging.CRITICAL)
        self.assertEqual(resp.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertIn("secret database password", "\n".join(logs.output))


######################################################################
#  B A D   D A T A   N E V E R   C A U S E S   A   5 0 0
######################################################################
class TestBadDataIsNeverA500(TestCase):
    """Sends the bad data of story #90 to every endpoint that reads a body"""

    @classmethod
    def setUpClass(cls):
        """Run once before all tests"""
        app.config["TESTING"] = True
        app.config["DEBUG"] = False
        app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URI
        app.logger.setLevel(logging.CRITICAL)

    def setUp(self):
        """Creates a wishlist with one item to send the bad data to"""
        self.client = app.test_client()
        resp = self.client.post(
            "/api/wishlists", json={"name": "Errors", "customer_id": 90}
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.wishlist_id = resp.get_json()["id"]
        resp = self.client.post(
            f"/api/wishlists/{self.wishlist_id}/items", json={"product_id": 9}
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.item_id = resp.get_json()["id"]

    def tearDown(self):
        """Removes the wishlist again"""
        self.client.delete(f"/api/wishlists/{self.wishlist_id}")

    def assert_json_client_error(self, resp, codes):
        """Asserts that resp is a JSON error with one of the expected codes"""
        self.assertIn(resp.status_code, codes, resp.get_data(as_text=True))
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertEqual(data["status"], resp.status_code)
        self.assertTrue(data["message"])
        self.assertNotIn("Traceback", resp.get_data(as_text=True))

    def test_bad_bodies(self):
        """It should answer every bad body with a JSON 400 or 415, never a 500"""
        endpoints = [
            ("post", "/api/wishlists"),
            ("put", f"/api/wishlists/{self.wishlist_id}"),
            ("post", f"/api/wishlists/{self.wishlist_id}/items"),
            ("put", f"/api/wishlists/{self.wishlist_id}/items/{self.item_id}"),
        ]
        json_type = "application/json"
        bodies = [
            ("no body", None, None),
            ("empty body", "", json_type),
            ("malformed JSON", "{not valid json", json_type),
            ("bytes that are not UTF-8", b"\xff\xfe", json_type),
            ("a JSON list", "[1, 2]", json_type),
            ("a JSON string", '"wishlist"', json_type),
            ("a JSON number", "42", json_type),
            ("JSON null", "null", json_type),
            ("an empty object", "{}", json_type),
            ("wrong types", '{"name": 5, "customer_id": "x", "product_id": "x", "note": 5}', json_type),
            ("floats", '{"name": "x", "customer_id": 1.5, "product_id": 1.5}', json_type),
            ("NaN", '{"name": "x", "customer_id": NaN, "product_id": NaN}', json_type),
            ("numbers too large", '{"name": "x", "customer_id": 99999999999999999999, '
             '"product_id": 99999999999999999999}', json_type),
            ("a NUL character", '{"name": "\\u0000", "customer_id": 1, "product_id": 1, '
             '"note": "\\u0000"}', json_type),
            ("Content-Type text/plain", '{"name": "x", "customer_id": 1, "product_id": 1}', "text/plain"),
        ]
        for method, url in endpoints:
            for label, body, content_type in bodies:
                with self.subTest(endpoint=f"{method.upper()} {url}", body=label):
                    kwargs = {}
                    if body is not None:
                        kwargs["data"] = body
                    if content_type is not None:
                        kwargs["content_type"] = content_type
                    resp = getattr(self.client, method)(url, **kwargs)
                    self.assert_json_client_error(
                        resp,
                        [status.HTTP_400_BAD_REQUEST, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE],
                    )

    def test_deeply_nested_json(self):
        """It should return a JSON 400, not a 500, for JSON nested too deeply to parse"""
        depth = 100000
        bodies = {
            "nested arrays": "[" * depth + "]" * depth,
            "nested arrays in a field": '{"name": ' + "[" * depth + "]" * depth + ', "customer_id": 1}',
        }
        for method, url in [
            ("post", "/api/wishlists"),
            ("put", f"/api/wishlists/{self.wishlist_id}"),
            ("post", f"/api/wishlists/{self.wishlist_id}/items"),
            ("put", f"/api/wishlists/{self.wishlist_id}/items/{self.item_id}"),
        ]:
            for label, body in bodies.items():
                with self.subTest(endpoint=f"{method.upper()} {url}", body=label):
                    resp = getattr(self.client, method)(url, data=body, content_type="application/json")
                    self.assert_json_client_error(resp, [status.HTTP_400_BAD_REQUEST])

    def test_customer_id_filter_not_an_integer(self):
        """It should return a JSON 400 for ?customer_id=abc"""
        for value in ["abc", "", "1.5"]:
            with self.subTest(customer_id=value):
                resp = self.client.get(f"/api/wishlists?customer_id={value}")
                self.assert_json_client_error(resp, [status.HTTP_400_BAD_REQUEST])

    def test_ids_too_large(self):
        """It should return a JSON 404 for ids too large for the database"""
        big = 99999999999999999999
        for method, url in [
            ("get", f"/api/wishlists/{big}"),
            ("get", f"/api/wishlists/{big}/items"),
            ("get", f"/api/wishlists/{self.wishlist_id}/items/{big}"),
            ("put", f"/api/wishlists/{big}/items/{self.item_id}/purchase"),
        ]:
            with self.subTest(endpoint=f"{method.upper()} {url}"):
                resp = getattr(self.client, method)(url)
                self.assert_json_client_error(resp, [status.HTTP_404_NOT_FOUND])

    def test_unknown_urls_and_methods(self):
        """It should return JSON, not an HTML page, for unknown URLs and methods"""
        for method, url, code in [
            ("get", "/nope", status.HTTP_404_NOT_FOUND),
            ("get", "/api/nope", status.HTTP_404_NOT_FOUND),
            ("get", "/api/wishlists/-1", status.HTTP_404_NOT_FOUND),
            ("patch", "/api/wishlists", status.HTTP_405_METHOD_NOT_ALLOWED),
            ("post", "/health", status.HTTP_405_METHOD_NOT_ALLOWED),
            ("delete", "/health", status.HTTP_405_METHOD_NOT_ALLOWED),
        ]:
            with self.subTest(endpoint=f"{method.upper()} {url}"):
                resp = getattr(self.client, method)(url)
                self.assert_json_client_error(resp, [code])
                if code == status.HTTP_405_METHOD_NOT_ALLOWED:
                    self.assertIn("GET", resp.headers["Allow"])

    def test_wrong_method_on_a_url_flask_restx_cannot_look_up(self):
        """It should return a JSON 405, not a 500, for a wrong method on an odd URL"""
        too_many_digits = "9" * 5000
        for method, url in [
            ("put", "/api//wishlists"),
            ("delete", "/api//wishlists"),
            ("patch", f"/api/wishlists/{self.wishlist_id}//items"),
            ("delete", f"/api/wishlists/{self.wishlist_id}/items//{self.item_id}/purchase"),
            ("post", f"/api/wishlists/{too_many_digits}"),
            ("get", f"/api/wishlists/{self.wishlist_id}/items/{too_many_digits}/purchase"),
        ]:
            with self.subTest(endpoint=f"{method.upper()} {url[:60]}"):
                resp = getattr(self.client, method)(url)
                self.assert_json_client_error(resp, [status.HTTP_405_METHOD_NOT_ALLOWED])
                self.assertTrue(resp.headers["Allow"])
