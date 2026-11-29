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

Every handler is registered twice: with Flask for the plain routes, and
with Flask-RESTX for the routes under /api. A request to either one gets
the same JSON for the same error.
"""
from flask import current_app as app  # Import Flask application
from werkzeug.exceptions import (
    BadRequest,
    MethodNotAllowed,
    NotFound,
    UnsupportedMediaType,
)
from service.models import DataValidationError
from service.routes import api
from . import status


######################################################################
# Error Handlers
######################################################################
@api.errorhandler(DataValidationError)
@app.errorhandler(DataValidationError)
def request_validation_error(error):
    """Handles Value Errors from bad data"""
    return bad_request(error)


@api.errorhandler(BadRequest)
@app.errorhandler(status.HTTP_400_BAD_REQUEST)
def bad_request(error):
    """Handles bad requests with 400_BAD_REQUEST"""
    message = str(error)
    app.logger.warning(message)
    return {
        "status": status.HTTP_400_BAD_REQUEST,
        "error": "Bad Request",
        "message": message,
    }, status.HTTP_400_BAD_REQUEST


@api.errorhandler(NotFound)
@app.errorhandler(status.HTTP_404_NOT_FOUND)
def not_found(error):
    """Handles resources not found with 404_NOT_FOUND"""
    message = str(error)
    app.logger.warning(message)
    return {
        "status": status.HTTP_404_NOT_FOUND,
        "error": "Not Found",
        "message": message,
    }, status.HTTP_404_NOT_FOUND


@api.errorhandler(MethodNotAllowed)
@app.errorhandler(status.HTTP_405_METHOD_NOT_ALLOWED)
def method_not_supported(error):
    """Handles unsupported HTTP methods with 405_METHOD_NOT_SUPPORTED"""
    message = str(error)
    app.logger.warning(message)
    headers = {}
    valid_methods = getattr(error, "valid_methods", None)
    if valid_methods:
        headers["Allow"] = ", ".join(valid_methods)
    return {
        "status": status.HTTP_405_METHOD_NOT_ALLOWED,
        "error": "Method not Allowed",
        "message": message,
    }, status.HTTP_405_METHOD_NOT_ALLOWED, headers


@api.errorhandler(UnsupportedMediaType)
@app.errorhandler(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)
def mediatype_not_supported(error):
    """Handles unsupported media requests with 415_UNSUPPORTED_MEDIA_TYPE"""
    message = str(error)
    app.logger.warning(message)
    return {
        "status": status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        "error": "Unsupported media type",
        "message": message,
    }, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE


@api.errorhandler
@app.errorhandler(status.HTTP_500_INTERNAL_SERVER_ERROR)
def internal_server_error(error):
    """Handles unexpected server error with 500_SERVER_ERROR"""
    # The real cause is only logged; clients must never see internal details
    app.logger.error(str(getattr(error, "original_exception", None) or error))
    return {
        "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
        "error": "Internal Server Error",
        "message": "Something went wrong",
    }, status.HTTP_500_INTERNAL_SERVER_ERROR
