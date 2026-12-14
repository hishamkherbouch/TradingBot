"""Integration tests for src/db.py against a throwaway SQLite database."""

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import setup_db
from src import db


class SqliteDbTest(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        db_path = Path(self._tmpdir.name) / "test.sqlite3"
        conn = sqlite3.connect(db_path)
        try:
            conn.executescript(setup_db.SQLITE_SCHEMA)
            conn.commit()
        finally:
            conn.close()
        self._env = mock.patch.dict(os.environ, {"DATABASE_URL": f"sqlite:///{db_path}"})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmpdir.cleanup()

    def test_clear_backtest_results_removes_only_backtest_rows(self):
        # Arrange
        for source in ("backtest", "live"):
            db.insert_trade("AAA", "2024-01-02", "buy", 10.0, 5.0, 0.3, source)
            db.upsert_snapshot("2024-01-02", source, 100.0, 50.0, {"AAA": 5.0})

        # Act
        db.clear_backtest_results()

        # Assert
        self.assertTrue(db.get_trades("backtest").empty)
        self.assertTrue(db.get_snapshots("backtest").empty)
        self.assertEqual(len(db.get_trades("live")), 1)
        self.assertEqual(len(db.get_snapshots("live")), 1)


if __name__ == "__main__":
    unittest.main()
