"""GitHub.com App authentication and bounded HTTP access.

Credentials are confined to this server-side package. Services consume repository
metadata; API responses and persisted connections never contain access tokens.
"""
