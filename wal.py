"""Last-resort write-ahead file for payment receipts, used ONLY when the database is unreachable at the moment a
successful_payment arrives. Records are re-ingested into payment_inbox by the retry worker.
NOTE: on Render's free tier the disk is ephemeral (lost on restart/deploy); the admin alert carries the same data."""
import json, logging, os
from pathlib import Path

log = logging.getLogger("wal")


def default_path() -> Path:
    return Path(os.getenv("PAYMENT_WAL_FILE", "/tmp/stars_payments_wal.jsonl"))


def append(rec: dict, path: Path | None = None) -> bool:
    p = path or default_path()
    try:
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        return True
    except OSError:
        log.exception("WAL append failed")
        return False


def take(path: Path | None = None) -> tuple[list[dict], list[Path]]:
    """Atomically move the WAL aside and return (records, tokens). Call done(tokens, failed) afterwards."""
    p = path or default_path()
    tokens: list[Path] = sorted(p.parent.glob(p.name + ".draining.*"))       # leftovers of an interrupted run
    if p.exists():
        tok = p.with_name(f"{p.name}.draining.{os.getpid()}.{int(__import__('time').time() * 1000)}")
        try:
            p.rename(tok)
            tokens.append(tok)
        except OSError:
            log.exception("WAL rename failed")
    recs: list[dict] = []
    for tok in tokens:
        try:
            for line in tok.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    try:
                        recs.append(json.loads(line))
                    except ValueError:
                        log.warning("WAL: skipped a corrupt line")
        except OSError:
            log.exception("WAL read failed: %s", tok)
    return recs, tokens


def done(tokens: list[Path], failed: list[dict], path: Path | None = None) -> None:
    for rec in failed:                                                       # keep what could not be ingested
        append(rec, path)
    for tok in tokens:
        try:
            tok.unlink()
        except OSError:
            pass
