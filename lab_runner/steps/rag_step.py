"""RAG steps: pin the prod backend to the collection the ingestion pipeline created."""

import time

from lab_runner.clients import openshift as oc
from lab_runner.clients.git import GitOps
from lab_runner.clients.gitea import GiteaClient
from lab_runner.config import Config
from lab_runner.steps.base import Step, StepResult

_LIST = (
    "from pymilvus import MilvusClient;"
    "print('\\n'.join(sorted(c for c in MilvusClient(uri='http://milvus-prod:19530').list_collections()"
    " if c.startswith('genaiops_'))))"
)


class PinProdCollectionStep(Step):
    """Wait for the doc-ingestion pipeline's collection in prod Milvus, then pin prod to it.

    Test follows the `latest` alias; prod is pinned to a specific collection. In the lab the
    participant picks it; here we take the newest genaiops_<timestamp> collection.
    """

    CONFIG_PATH = "canopy/prod/backend/config.yaml"

    def __init__(self, render_config, timeout: int = 1800, description: str | None = None):
        """render_config(username, cluster_domain, vector_db_id) -> prod backend config.yaml"""
        self.render_config = render_config
        self.timeout = timeout
        self.description = description or "Pin prod backend to the ingested collection"
        self.active_description = "Waiting for the ingestion pipeline's collection in prod..."

    def verify(self, config: Config) -> bool:
        client = GiteaClient(config.gitea_url, config.username, config.password)
        content = client.get_file(config.username, "genaiops-gitops", self.CONFIG_PATH) or ""
        return "vector_db_id: genaiops_" in content

    def _collections(self, config: Config) -> list[str]:
        r = oc.exec_in_pod("app.kubernetes.io/name=canopy-be", config.prod_namespace,
                           ["python3", "-c", _LIST], timeout=60)
        return [c for c in r.stdout.split() if c.startswith("genaiops_")] if r.returncode == 0 else []

    def run(self, config: Config) -> StepResult:
        deadline = time.time() + self.timeout
        collections: list[str] = []
        while time.time() < deadline:
            try:
                collections = self._collections(config)
            except Exception:
                collections = []
            if collections:
                break
            time.sleep(30)
        if not collections:
            return StepResult.failed("No genaiops_* collection in prod Milvus yet (is the ingestion pipeline done?)")

        collection = collections[-1]
        git = GitOps(config.gitops_repo_url, config.username, config.password)
        try:
            git.clone()
            git.write_file(self.CONFIG_PATH, self.render_config(config.username, config.cluster_domain, collection))
            git.commit_and_push(f"📌 Prod reads collection {collection}")
            return StepResult.success(f"prod pinned to {collection}")
        except Exception as e:
            return StepResult.failed(str(e))
        finally:
            git.cleanup()
