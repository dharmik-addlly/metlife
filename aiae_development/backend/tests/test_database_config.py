import unittest

from tests.database_fakes import make_config


class DatabaseConfigTests(unittest.TestCase):
    def test_builds_postgresql_asyncpg_url(self) -> None:
        url = make_config().get_database_url().render_as_string(hide_password=False)

        self.assertEqual(
            url,
            "postgresql+asyncpg://postgres:secret@127.0.0.1:5432/AIAE",
        )

    def test_builds_psycopg_checkpoint_connection_string(self) -> None:
        connection_string = make_config().get_psycopg_connection_string()

        self.assertEqual(
            connection_string,
            "postgresql://postgres:secret@127.0.0.1:5432/AIAE",
        )

    def test_reports_pool_ceiling_per_process(self) -> None:
        config = make_config(POSTGRES_POOL_SIZE=7, POSTGRES_MAX_OVERFLOW=4)

        self.assertEqual(config.max_pool_connections_per_process, 11)


if __name__ == "__main__":
    unittest.main()
