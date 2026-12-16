"""Index the registered workspace through the normal ingestion path."""

from __future__ import annotations

from uuid import uuid4

from graphguard.config import Settings, load_workspace
from graphguard.db import IngestionJob, Workspace
from graphguard.ingestion.indexer import run_job, workspace_id
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def main() -> None:
    settings = Settings()
    config = load_workspace(settings.workspace_config)
    ws_id = workspace_id(config)
    job_id = uuid4().hex
    engine = create_engine(settings.database_url)
    with Session(engine) as session, session.begin():
        if session.get(Workspace, ws_id) is None:
            session.add(Workspace(id=ws_id, name=config.name, config_hash=config.digest()))
            session.flush()
        session.add(IngestionJob(id=job_id, workspace_id=ws_id, state="queued", report={}))
    run_job(settings.database_url, config, job_id)
    with Session(engine) as session:
        job = session.get(IngestionJob, job_id)
        print(job.report)


if __name__ == "__main__":
    main()
