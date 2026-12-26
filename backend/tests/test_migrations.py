"""The Alembic migrations build the schema the models describe.

Every other test runs on a schema made by `Base.metadata.create_all`, while
production runs the migrations. A model change without a migration (or a
migration that drops a foreign key's ON DELETE) would pass every other test
and break the deployed API, so this builds the schema from the migrations in
a scratch Postgres schema and compares it with the models.
"""

import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app.config import settings
from app.db import Base

BACKEND = Path(__file__).resolve().parent.parent

# Differences that are deliberate, not drift:
# - remove_index: the migrations add indexes tuned on benchmark data
#   (0002_indexes, 0003_question_rand) that the models do not declare.
# - modify_default: the migrations set server defaults where the models use
#   Python-side defaults; both give the same rows.
# - modify_nullable on columns with a server default (created_at and friends):
#   the database always fills them.
IGNORED = {"remove_index", "modify_default"}


def _flatten(diffs):
    for d in diffs:
        if isinstance(d, list):
            yield from d
        else:
            yield d


def _is_ignored(diff):
    kind = diff[0]
    if kind in IGNORED:
        return True
    if kind == "modify_nullable":
        _, _, table, column, existing, *_ = diff
        return existing.get("existing_server_default") is not None
    return False


@pytest.fixture
def scratch_schema(engine, monkeypatch):
    name = f"migcheck_{uuid.uuid4().hex[:8]}"
    with engine.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{name}"'))
    base = engine.url.render_as_string(hide_password=False)
    sep = "&" if "?" in base else "?"
    url = f"{base}{sep}options=-csearch_path%3D{name}"
    monkeypatch.setattr(settings, "database_url", url)
    scratch = create_engine(url)
    try:
        yield scratch, name
    finally:
        scratch.dispose()
        with engine.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{name}" CASCADE'))


def _alembic():
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.set_main_option("path_separator", "os")
    return cfg


def _diff(scratch):
    with scratch.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        return [d for d in _flatten(compare_metadata(ctx, Base.metadata)) if not _is_ignored(d)]


def test_migrations_build_the_schema_the_models_describe(scratch_schema):
    scratch, name = scratch_schema
    command.upgrade(_alembic(), "head")
    with scratch.connect() as conn:
        assert conn.execute(text("SELECT current_schema()")).scalar() == name
    assert _diff(scratch) == []


def test_foreign_keys_cascade_the_same_way_in_migrations_and_models(scratch_schema):
    # compare_metadata does not report a changed ON DELETE on every Alembic
    # version, and deleting questions on reprocess depends on these cascades.
    scratch, name = scratch_schema
    command.upgrade(_alembic(), "head")
    insp = inspect(scratch)

    def fks_of(table_fks):
        return {
            (tuple(fk["constrained_columns"]), fk["referred_table"], (fk.get("options") or {}).get("ondelete"))
            for fk in table_fks
        }

    for table in Base.metadata.sorted_tables:
        expected = {
            (tuple(c.parent.name for c in fk.elements), fk.elements[0].column.table.name, fk.ondelete)
            for fk in table.foreign_key_constraints
        }
        assert fks_of(insp.get_foreign_keys(table.name, schema=name)) == expected, table.name


def test_migrations_downgrade_cleanly_and_upgrade_again(scratch_schema):
    scratch, name = scratch_schema
    cfg = _alembic()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    assert set(inspect(scratch).get_table_names(schema=name)) <= {"alembic_version"}
    command.upgrade(cfg, "head")
    assert _diff(scratch) == []


def test_there_is_a_single_migration_head():
    from alembic.script import ScriptDirectory

    assert len(ScriptDirectory.from_config(_alembic()).get_heads()) == 1
