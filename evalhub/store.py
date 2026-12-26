"""Project-scoped optimistic writes. SQLite locally, PostgreSQL via DATABASE_URL."""
import os
import json
from redis import Redis, RedisError
from .cases import digest
from pathlib import Path
from sqlalchemy import Column, String, Integer, JSON, MetaData, Table, select, create_engine
from sqlalchemy.exc import IntegrityError

ROOT=Path(__file__).resolve().parents[1]/"runs/hub"
meta=MetaData()
records=Table("hub_records",meta,Column("project",String(72),primary_key=True),
              Column("kind",String(16),primary_key=True),Column("id",String(72),primary_key=True),
              Column("revision",Integer,nullable=False),Column("doc",JSON,nullable=False))


class Conflict(Exception):
    pass


class Store:
    def __init__(self,url=None):
        ROOT.mkdir(parents=True,exist_ok=True)
        self.engine=create_engine(url or os.getenv("RP_DATABASE_URL") or "sqlite:///"+(ROOT/"eval.db").as_posix(),pool_pre_ping=True)
        meta.create_all(self.engine)
        cache_url=os.getenv("RP_REDIS_URL")
        self.cache=Redis.from_url(cache_url,socket_connect_timeout=.3,socket_timeout=.3) if cache_url and not url else None

    def put(self,project,kind,key,doc,rev=0):
        with self.engine.begin() as conn:
            if not rev:
                try:
                    conn.execute(records.insert().values(project=project,kind=kind,id=key,revision=1,doc=doc))
                except IntegrityError as exc: raise Conflict() from exc
            else:
                update=records.update().filter_by(project=project,kind=kind,id=key,revision=rev)
                if conn.execute(update.values(doc=doc,revision=rev+1)).rowcount!=1:
                    raise Conflict()
        return rev+1

    def get(self,project,kind,key):
        # Cache only immutable, content-addressed suites. Jobs and permissions always bypass it.
        cached=self.cache is not None and kind=="suite" and len(key)==64
        if cached:
            name="rp:suite:"+digest([project,key])
            try:
                raw=self.cache.get(name)
                if raw:
                    doc=json.loads(raw)
                    if digest(doc)==key: return doc,1
            except (RedisError,ValueError): pass
        with self.engine.connect() as conn:
            row=conn.execute(select(records).filter_by(project=project,kind=kind,id=key)).first()
            if not row: raise KeyError(key)
        if cached:
            try: self.cache.setex(name,300,json.dumps(row.doc))
            except RedisError: pass
        return row.doc,row.revision

    def items(self,project,kind):
        with self.engine.connect() as conn:
            return [(r.id,r.doc,r.revision) for r in conn.execute(select(records).filter_by(project=project,kind=kind))]
