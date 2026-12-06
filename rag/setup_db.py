"""Create / update the database schema:  python -m rag.setup_db"""
from rag.config import ROOT, get_conn


def main() -> None:
    sql = (ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")
    with get_conn() as conn:
        conn.execute(sql)  # the file is idempotent, so re-running is safe
    print("Schema applied.")


if __name__ == "__main__":
    main()
