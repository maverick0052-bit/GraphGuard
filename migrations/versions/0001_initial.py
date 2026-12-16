"""Frozen initial PostgreSQL schema.

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "CREATE TABLE workspaces (\n\tid VARCHAR(64) NOT NULL, \n\tname VARCHAR(255) NOT NULL, \n\tconfig_hash VARCHAR(64) NOT NULL, \n\tactive_snapshot_id VARCHAR(64), \n\tPRIMARY KEY (id)\n)"
    )
    op.execute(
        "CREATE TABLE ingestion_jobs (\n\tid VARCHAR(64) NOT NULL, \n\tworkspace_id VARCHAR(64) NOT NULL, \n\tstate VARCHAR(16) NOT NULL, \n\tsnapshot_id VARCHAR(64), \n\terror TEXT, \n\treport JSON NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(workspace_id) REFERENCES workspaces (id)\n)"
    )
    op.execute("CREATE INDEX ix_ingestion_jobs_workspace_id ON ingestion_jobs (workspace_id)")
    op.execute(
        "CREATE TABLE repositories (\n\tid VARCHAR(64) NOT NULL, \n\tworkspace_id VARCHAR(64) NOT NULL, \n\tslug VARCHAR(128) NOT NULL, \n\tpath TEXT NOT NULL, \n\tservice VARCHAR(128) NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (workspace_id, slug), \n\tFOREIGN KEY(workspace_id) REFERENCES workspaces (id)\n)"
    )
    op.execute("CREATE INDEX ix_repositories_workspace_id ON repositories (workspace_id)")
    op.execute(
        "CREATE TABLE workspace_snapshots (\n\tid VARCHAR(64) NOT NULL, \n\tworkspace_id VARCHAR(64) NOT NULL, \n\tconfig_hash VARCHAR(64) NOT NULL, \n\textractor_version VARCHAR(32) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(workspace_id) REFERENCES workspaces (id)\n)"
    )
    op.execute(
        "CREATE INDEX ix_workspace_snapshots_workspace_id ON workspace_snapshots (workspace_id)"
    )
    op.execute(
        "CREATE TABLE repository_snapshots (\n\tid VARCHAR(64) NOT NULL, \n\tworkspace_snapshot_id VARCHAR(64) NOT NULL, \n\trepository_id VARCHAR(64) NOT NULL, \n\tcommit_id VARCHAR(64) NOT NULL, \n\tdirty_at_index BOOLEAN NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (workspace_snapshot_id, repository_id), \n\tFOREIGN KEY(workspace_snapshot_id) REFERENCES workspace_snapshots (id), \n\tFOREIGN KEY(repository_id) REFERENCES repositories (id)\n)"
    )
    op.execute(
        "CREATE INDEX ix_repository_snapshots_repository_id ON repository_snapshots (repository_id)"
    )
    op.execute(
        "CREATE INDEX ix_repository_snapshots_workspace_snapshot_id ON repository_snapshots (workspace_snapshot_id)"
    )
    op.execute(
        "CREATE TABLE retrieval_runs (\n\tid VARCHAR(64) NOT NULL, \n\tworkspace_snapshot_id VARCHAR(64) NOT NULL, \n\tissue_hash VARCHAR(64) NOT NULL, \n\tsettings_hash VARCHAR(64) NOT NULL, \n\tresults JSON NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(workspace_snapshot_id) REFERENCES workspace_snapshots (id)\n)"
    )
    op.execute(
        "CREATE INDEX ix_retrieval_runs_workspace_snapshot_id ON retrieval_runs (workspace_snapshot_id)"
    )
    op.execute(
        "CREATE TABLE evidence_bundles (\n\tid VARCHAR(64) NOT NULL, \n\tretrieval_run_id VARCHAR(64) NOT NULL, \n\tworkspace_snapshot_id VARCHAR(64) NOT NULL, \n\tmode VARCHAR(16) NOT NULL, \n\taliases JSON NOT NULL, \n\tevidence_ids JSON NOT NULL, \n\trendered_input_hash VARCHAR(64) NOT NULL, \n\taccounting JSON NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(retrieval_run_id) REFERENCES retrieval_runs (id), \n\tFOREIGN KEY(workspace_snapshot_id) REFERENCES workspace_snapshots (id)\n)"
    )
    op.execute(
        "CREATE INDEX ix_evidence_bundles_retrieval_run_id ON evidence_bundles (retrieval_run_id)"
    )
    op.execute(
        "CREATE INDEX ix_evidence_bundles_workspace_snapshot_id ON evidence_bundles (workspace_snapshot_id)"
    )
    op.execute(
        "CREATE TABLE source_files (\n\tid VARCHAR(64) NOT NULL, \n\trepository_snapshot_id VARCHAR(64) NOT NULL, \n\tpath TEXT NOT NULL, \n\tblob_id VARCHAR(64) NOT NULL, \n\tcontent_hash VARCHAR(64) NOT NULL, \n\tcontent BYTEA NOT NULL, \n\tline_count INTEGER NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (repository_snapshot_id, path), \n\tFOREIGN KEY(repository_snapshot_id) REFERENCES repository_snapshots (id)\n)"
    )
    op.execute(
        "CREATE INDEX ix_source_files_repository_snapshot_id ON source_files (repository_snapshot_id)"
    )
    op.execute(
        "CREATE TABLE evidence (\n\tid VARCHAR(64) NOT NULL, \n\tworkspace_snapshot_id VARCHAR(64) NOT NULL, \n\tfile_id VARCHAR(64), \n\tstart_line INTEGER NOT NULL, \n\tend_line INTEGER NOT NULL, \n\textractor_rule VARCHAR(128) NOT NULL, \n\textractor_version VARCHAR(32) NOT NULL, \n\torigin_kind VARCHAR(32) NOT NULL, \n\tconfig_hash VARCHAR(64), \n\tconfig_key TEXT, \n\tconfig_value TEXT, \n\tPRIMARY KEY (id), \n\tCONSTRAINT evidence_origin_valid CHECK ((origin_kind = 'source' AND file_id IS NOT NULL) OR (origin_kind <> 'source' AND config_hash IS NOT NULL)), \n\tFOREIGN KEY(workspace_snapshot_id) REFERENCES workspace_snapshots (id), \n\tFOREIGN KEY(file_id) REFERENCES source_files (id)\n)"
    )
    op.execute("CREATE INDEX ix_evidence_file_id ON evidence (file_id)")
    op.execute("CREATE INDEX ix_evidence_file_lines ON evidence (file_id, start_line, end_line)")
    op.execute("CREATE INDEX ix_evidence_workspace_snapshot_id ON evidence (workspace_snapshot_id)")
    op.execute(
        "CREATE TABLE plans (\n\tid VARCHAR(64) NOT NULL, \n\tevidence_bundle_id VARCHAR(64) NOT NULL, \n\tworkspace_snapshot_id VARCHAR(64) NOT NULL, \n\tprovider VARCHAR(128) NOT NULL, \n\tpayload JSON NOT NULL, \n\tusage JSON NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(evidence_bundle_id) REFERENCES evidence_bundles (id), \n\tFOREIGN KEY(workspace_snapshot_id) REFERENCES workspace_snapshots (id)\n)"
    )
    op.execute("CREATE INDEX ix_plans_evidence_bundle_id ON plans (evidence_bundle_id)")
    op.execute("CREATE INDEX ix_plans_workspace_snapshot_id ON plans (workspace_snapshot_id)")
    op.execute(
        "CREATE TABLE chunks (\n\tid VARCHAR(64) NOT NULL, \n\tworkspace_snapshot_id VARCHAR(64) NOT NULL, \n\tfile_id VARCHAR(64) NOT NULL, \n\tevidence_id VARCHAR(64) NOT NULL, \n\tstart_line INTEGER NOT NULL, \n\tend_line INTEGER NOT NULL, \n\tsearch_text TEXT NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(workspace_snapshot_id) REFERENCES workspace_snapshots (id), \n\tFOREIGN KEY(file_id) REFERENCES source_files (id), \n\tFOREIGN KEY(evidence_id) REFERENCES evidence (id)\n)"
    )
    op.execute("CREATE INDEX ix_chunks_file_id ON chunks (file_id)")
    op.execute("CREATE INDEX ix_chunks_workspace_snapshot_id ON chunks (workspace_snapshot_id)")
    op.execute(
        "CREATE TABLE graph_nodes (\n\tid VARCHAR(64) NOT NULL, \n\tworkspace_snapshot_id VARCHAR(64) NOT NULL, \n\tfile_id VARCHAR(64), \n\tkind VARCHAR(32) NOT NULL, \n\tcanonical_name TEXT NOT NULL, \n\tevidence_id VARCHAR(64), \n\tattributes JSON NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(workspace_snapshot_id) REFERENCES workspace_snapshots (id), \n\tFOREIGN KEY(file_id) REFERENCES source_files (id), \n\tFOREIGN KEY(evidence_id) REFERENCES evidence (id)\n)"
    )
    op.execute(
        "CREATE INDEX ix_graph_nodes_workspace_snapshot_id ON graph_nodes (workspace_snapshot_id)"
    )
    op.execute(
        "CREATE TABLE unresolved_references (\n\tid VARCHAR(64) NOT NULL, \n\tworkspace_snapshot_id VARCHAR(64) NOT NULL, \n\tfile_id VARCHAR(64) NOT NULL, \n\tkind VARCHAR(32) NOT NULL, \n\tvalue TEXT NOT NULL, \n\treason VARCHAR(128) NOT NULL, \n\tevidence_id VARCHAR(64) NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(workspace_snapshot_id) REFERENCES workspace_snapshots (id), \n\tFOREIGN KEY(file_id) REFERENCES source_files (id), \n\tFOREIGN KEY(evidence_id) REFERENCES evidence (id)\n)"
    )
    op.execute(
        "CREATE INDEX ix_unresolved_references_workspace_snapshot_id ON unresolved_references (workspace_snapshot_id)"
    )
    op.execute(
        "CREATE TABLE validation_results (\n\tid VARCHAR(64) NOT NULL, \n\tplan_id VARCHAR(64) NOT NULL, \n\tworkspace_snapshot_id VARCHAR(64) NOT NULL, \n\tresult JSON NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(plan_id) REFERENCES plans (id), \n\tFOREIGN KEY(workspace_snapshot_id) REFERENCES workspace_snapshots (id)\n)"
    )
    op.execute("CREATE INDEX ix_validation_results_plan_id ON validation_results (plan_id)")
    op.execute(
        "CREATE INDEX ix_validation_results_workspace_snapshot_id ON validation_results (workspace_snapshot_id)"
    )
    op.execute(
        "CREATE TABLE graph_edges (\n\tid VARCHAR(64) NOT NULL, \n\tworkspace_snapshot_id VARCHAR(64) NOT NULL, \n\tsource_id VARCHAR(64) NOT NULL, \n\ttarget_id VARCHAR(64) NOT NULL, \n\tkind VARCHAR(32) NOT NULL, \n\tresolution_status VARCHAR(32) NOT NULL, \n\textractor_rule VARCHAR(128) NOT NULL, \n\tevidence_ids JSON NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(workspace_snapshot_id) REFERENCES workspace_snapshots (id), \n\tFOREIGN KEY(source_id) REFERENCES graph_nodes (id), \n\tFOREIGN KEY(target_id) REFERENCES graph_nodes (id)\n)"
    )
    op.execute("CREATE INDEX ix_graph_edges_source_id ON graph_edges (source_id)")
    op.execute("CREATE INDEX ix_graph_edges_target_id ON graph_edges (target_id)")
    op.execute(
        "CREATE INDEX ix_graph_edges_workspace_snapshot_id ON graph_edges (workspace_snapshot_id)"
    )


def downgrade():
    op.execute("DROP TABLE graph_edges")
    op.execute("DROP TABLE validation_results")
    op.execute("DROP TABLE unresolved_references")
    op.execute("DROP TABLE graph_nodes")
    op.execute("DROP TABLE chunks")
    op.execute("DROP TABLE plans")
    op.execute("DROP TABLE evidence")
    op.execute("DROP TABLE source_files")
    op.execute("DROP TABLE evidence_bundles")
    op.execute("DROP TABLE retrieval_runs")
    op.execute("DROP TABLE repository_snapshots")
    op.execute("DROP TABLE workspace_snapshots")
    op.execute("DROP TABLE repositories")
    op.execute("DROP TABLE ingestion_jobs")
    op.execute("DROP TABLE workspaces")
