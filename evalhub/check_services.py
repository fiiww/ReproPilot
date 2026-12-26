"""Run in a disposable PostgreSQL + Redis deployment, with no model calls."""
import json
import os
import unittest
import uuid
from .cases import compare, demo, digest
from .jobs import Options, create, advance
from .store import Store, records


class Services(unittest.TestCase):
    def test_persistence_and_cache(self):
        self.assertTrue(os.getenv("RP_DATABASE_URL", "").startswith("postgresql+psycopg://"))
        self.assertTrue(os.getenv("RP_REDIS_URL"))
        db = Store()
        self.addCleanup(db.engine.dispose)
        self.addCleanup(db.cache.close)
        project = "integration-" + uuid.uuid4().hex
        suite = compare(**demo())
        key = digest(suite)
        name = "rp:suite:" + digest([project, key])

        def cleanup():
            with db.engine.begin() as conn:
                conn.execute(records.delete().where(records.c.project == project))
        self.addCleanup(cleanup)
        self.addCleanup(db.cache.delete, name)
        self.assertTrue(db.cache.ping())
        db.put(project, "suite", key, suite)
        self.assertEqual(db.get(project, "suite", key)[0], suite)
        self.assertEqual(json.loads(db.cache.get(name)), suite)
        self.assertGreater(db.cache.ttl(name), 0)
        with self.assertRaises(KeyError):
            db.get(project + "-other", "suite", key)
        job = create(db, project, key, Options(limit=2), "check")
        advance(db, project, job)
        db.engine.dispose()
        db.cache.delete(name)
        advance(db, project, job)
        result, _ = db.get(project, "job", job)
        self.assertEqual(result["status"], "done")
        self.assertEqual(len(result["results"]), 2)
        self.assertEqual(json.loads(db.cache.get(name)), suite)
