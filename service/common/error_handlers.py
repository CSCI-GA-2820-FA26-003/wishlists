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
Module: error_handlers

Every error is returned as JSON with the same three fields, never as HTML:
{"status": 404, "error": "Not Found", "message": "..."}

Flask-RESTX answers the errors of the routes under /api and Flask answers
the others, such as /, /health and unknown URLs. Each handler below is
registered with both, so the format is the same everywhere.
"""
from flask import current_app as app  # Import Flask application
from werkzeug.exceptions import HTTPException
from service.models import DataValidationError
from service.routes import api
from . import status


def error_response(code, error, message, headers=None):
    """Builds the JSON body, status code and headers of an error"""
    return {"status": code, "error": error, "message": message}, code, headers or {}


######################################################################
# Error Handlers
######################################################################
@api.errorhandler(DataValidationError)
@app.errorhandler(DataValidationError)
def request_validation_error(error):
    """Handles bad data that the models reject with 400_BAD_REQUEST"""
    message = str(error)
    app.logger.warning(message)
    return error_response(status.HTTP_400_BAD_REQUEST, "Bad Request", message)


@api.errorhandler(HTTPException)
@app.errorhandler(HTTPException)
def http_error(error):
    """Handles every HTTP error: 400, 404, 405, 415 and any other one"""
    if error.code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        return internal_server_error(error)
    message = str(error)
    app.logger.warning("%s: %s", error.code, message)
    headers = {}
    valid_methods = getattr(error, "valid_methods", None)
    if valid_methods:
        # A 405 tells the client which methods the URL does support
        headers["Allow"] = ", ".join(valid_methods)
    return error_response(error.code, error.name, message, headers)


@api.errorhandler
@app.errorhandler(status.HTTP_500_INTERNAL_SERVER_ERROR)
def internal_server_error(error):
    """Handles unexpected server errors with 500_SERVER_ERROR"""
    # The real cause is only logged; clients must never see internal details
    cause = getattr(error, "original_exception", None) or error
    app.logger.error("Internal server error: %r", cause)
    return error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "Internal Server Error",
        "Something went wrong",
    )
