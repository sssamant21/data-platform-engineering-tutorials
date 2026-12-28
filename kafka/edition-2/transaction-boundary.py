"""Chapter 029. Two SQLite files illustrate independent commit boundaries."""
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path


def attempt(root, outcome, guarded):
    """Model a single available input at offset 40 and a separate mock charge."""
    if outcome not in ("abort", "commit"):
        raise ValueError("supply a known outcome")
    with closing(sqlite3.connect(root / "stream.db")) as stream:
        stream.execute("CREATE TABLE IF NOT EXISTS results(event_id TEXT)")
        stream.execute("CREATE TABLE IF NOT EXISTS progress(pos INTEGER)")
        if not stream.execute("SELECT 1 FROM progress").fetchone():
            stream.execute("INSERT INTO progress VALUES (40)")
        stream.commit()
        pos = stream.execute("SELECT pos FROM progress").fetchone()[0]
        with closing(sqlite3.connect(root / "provider.db")) as provider:
            provider.execute("CREATE TABLE IF NOT EXISTS charges(event_id TEXT)")
            if pos == 40:
                with provider:
                    if guarded:
                        provider.execute(
                            "CREATE UNIQUE INDEX IF NOT EXISTS once_per_event "
                            "ON charges(event_id)"
                        )
                        provider.execute(
                            "INSERT INTO charges VALUES ('pay-42') "
                            "ON CONFLICT(event_id) DO NOTHING"
                        )
                    else:
                        provider.execute("INSERT INTO charges VALUES ('pay-42')")
                stream.execute("BEGIN")
                stream.execute("INSERT INTO results VALUES ('pay-42')")
                stream.execute("UPDATE progress SET pos=41")
                if outcome == "commit":
                    stream.commit()
                else:
                    stream.rollback()
            charges = provider.execute("SELECT count(*) FROM charges").fetchone()[0]
        results = stream.execute("SELECT count(*) FROM results").fetchone()[0]
        pos = stream.execute("SELECT pos FROM progress").fetchone()[0]
        return pos, results, charges


if __name__ == "__main__":
    for guarded in (False, True):
        with TemporaryDirectory() as directory:
            for step, outcome in (("first", "abort"), ("restart", "commit")):
                pos, results, charges = attempt(Path(directory), outcome, guarded)
                print(f"guard={guarded} {step} | next={pos} results={results} charges={charges}")
