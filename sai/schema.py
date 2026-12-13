"""Database schema name used by both runtime and migrations."""
import os

DB_SCHEMA = os.environ.get("SAI_DB_SCHEMA", "sai_2601")
