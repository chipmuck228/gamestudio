import sqlite3
from contextlib import contextmanager, closing
from tempfile import TemporaryFile


class Store:
    def __init__(self, root):
        self.root = root
        self.files = root / "artifacts"
        self.files.mkdir(exist_ok=True)
        self.path = root / "studio.sqlite"
        with closing(sqlite3.connect(self.path)) as db:
            version = db.execute("pragma user_version").fetchone()[0]
            if version == 0:
                if db.execute("select count(*) from sqlite_master").fetchone()[0]:
                    raise RuntimeError("Refusing unversioned non-empty database")
                db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE projects(project_id TEXT PRIMARY KEY, name TEXT, created_at TEXT,
                                      row_version INTEGER, archived INTEGER DEFAULT 0);
                CREATE INDEX timeline ON projects(created_at,project_id);
                CREATE TABLE members(project_id TEXT REFERENCES projects, actor TEXT, role TEXT,
                                     PRIMARY KEY(project_id,actor));
                CREATE TABLE receipts(actor TEXT, scope TEXT, token TEXT, request TEXT, result TEXT,
                                      PRIMARY KEY(actor,scope,token));
                PRAGMA user_version=1;
                COMMIT;
                """)
            if version in (0,1):
                db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE pilot(pid TEXT PRIMARY KEY REFERENCES projects, state TEXT NOT NULL);
                CREATE TABLE events(seq INTEGER PRIMARY KEY, pid TEXT, event TEXT);
                CREATE TABLE intents(pid TEXT, version INTEGER, state TEXT, body TEXT, PRIMARY KEY(pid,version));
                PRAGMA user_version=2;
                COMMIT;
                """)
            if version in (0,1,2):
                db.execute("BEGIN IMMEDIATE")
                db.execute("CREATE TABLE IF NOT EXISTS modules(name TEXT PRIMARY KEY, version INTEGER NOT NULL)")
                if not db.execute("SELECT 1 FROM modules WHERE name='style'").fetchone():
                    db.execute("CREATE TABLE style_events(pid TEXT REFERENCES projects, seq INTEGER, digest TEXT, data BLOB, PRIMARY KEY(pid,seq))")
                    db.execute("INSERT INTO modules VALUES('style',1)")
                if db.execute("SELECT version FROM modules WHERE name='style'").fetchone()[0]==1:
                    db.execute("CREATE TABLE style_jobs(id TEXT PRIMARY KEY,pid TEXT REFERENCES projects,body BLOB)")
                    db.execute("CREATE INDEX style_owner ON style_jobs(pid)")
                    db.execute("UPDATE modules SET version=2 WHERE name='style'")
                if not db.execute("SELECT 1 FROM modules WHERE name='scene'").fetchone():
                    db.execute("CREATE TABLE IF NOT EXISTS scene_events(pid TEXT REFERENCES projects, seq INTEGER, digest TEXT, data BLOB, PRIMARY KEY(pid,seq))")
                    db.execute("CREATE TABLE IF NOT EXISTS scene_jobs(id TEXT PRIMARY KEY,pid TEXT REFERENCES projects,body BLOB)")
                    db.execute("CREATE INDEX IF NOT EXISTS scene_owner ON scene_jobs(pid)")
                    db.execute("INSERT INTO modules VALUES('scene',1)")
                if not db.execute("SELECT 1 FROM modules WHERE name='extraction'").fetchone():
                    db.execute("CREATE TABLE IF NOT EXISTS extraction_events(pid TEXT REFERENCES projects, seq INTEGER, digest TEXT, data BLOB, PRIMARY KEY(pid,seq))")
                    db.execute("INSERT INTO modules VALUES('extraction',1)")
                db.commit()
        if self.ready():
            raise RuntimeError("Storage or database migration check failed")

    @contextmanager
    def transaction(self, write=False):
        with (
            closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)) as db,
            db,
        ):
            db.row_factory = sqlite3.Row
            db.execute("pragma foreign_keys=on")
            db.execute("begin immediate" if write else "begin")
            yield db

    def ready(self):
        blockers = []
        try:
            with self.transaction(True) as db:
                if db.execute("pragma user_version").fetchone()[0] != 2:
                    blockers.append("migration")
                db.execute(
                    "select project_id,name,created_at,row_version,archived from projects limit 0"
                )
                if db.execute("SELECT version FROM modules WHERE name='style'").fetchone()[0] != 2:
                    blockers.append("style")
                if db.execute("SELECT version FROM modules WHERE name='scene'").fetchone()[0] != 1:
                    blockers.append("scene")
                if db.execute("SELECT version FROM modules WHERE name='extraction'").fetchone()[0] != 1:
                    blockers.append("extraction")
                db.execute("SELECT pid,seq,digest,data FROM style_events LIMIT 0")
                db.execute("SELECT id,pid,body FROM style_jobs LIMIT 0")
                db.execute("SELECT pid,seq,digest,data FROM scene_events LIMIT 0")
                db.execute("SELECT id,pid,body FROM scene_jobs LIMIT 0")
                db.execute("SELECT pid,seq,digest,data FROM extraction_events LIMIT 0")
                if not blockers:
                    # Exercise a real main-file write. Never commit a probe.
                    db.execute(
                        "insert into receipts values (?,?,?,?,?)",
                        ("__probe__", "ready", "rollback", "{}", "null"),
                    )
                db.rollback()
                db.execute("select actor,role from members limit 0")
                db.execute("select token from receipts limit 0")
        except sqlite3.Error:
            blockers.append("sqlite")
        try:
            with TemporaryFile(dir=self.files) as f:
                f.write(b"x")
                f.seek(0)
                if f.read() != b"x":
                    blockers.append("storage")
        except OSError:
            blockers.append("storage")
        return blockers
