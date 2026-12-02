from __future__ import annotations

import sys
from pathlib import Path

from alembic.config import Config

from alembic import command


def alembic_config() -> Config:
    root = Path(__file__).resolve().parent.parent
    cfg = Config()
    cfg.set_main_option("script_location", str(root / "alembic"))
    return cfg


def upgrade_head() -> None:
    command.upgrade(alembic_config(), "head")


def main() -> int:
    upgrade_head()
    print("migrations applied (head)")  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
