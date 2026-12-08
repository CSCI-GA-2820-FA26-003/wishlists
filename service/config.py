"""
Global Configuration for Application
"""
import os
import logging

# Service version reported by the root URL
VERSION = "1.0.0"

# Get configuration from environment
DATABASE_URI = os.getenv(
    "DATABASE_URI",
    "postgresql+psycopg://postgres:postgres@localhost:5432/postgres"
)

# Configure SQLAlchemy
SQLALCHEMY_DATABASE_URI = DATABASE_URI
SQLALCHEMY_TRACK_MODIFICATIONS = False
# SQLALCHEMY_POOL_SIZE = 2
# Test a pooled connection before using it, so that the first request after
# PostgreSQL restarts does not fail on a connection the database has closed
SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

# Secret for session management
SECRET_KEY = os.getenv("SECRET_KEY", "sup3r-s3cr3t")
LOGGING_LEVEL = logging.INFO

# Keep Flask-RESTX from appending its own hint to the message of a 404
RESTX_ERROR_404_HELP = False

# List endpoint summaries when Swagger UI opens.
SWAGGER_UI_DOC_EXPANSION = "list"

# Keep the existing response fields fixed when marshalling API responses.
RESTX_MASK_HEADER = ""
RESTX_MASK_SWAGGER = False
