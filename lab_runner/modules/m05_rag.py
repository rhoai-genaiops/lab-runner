"""Module 5: Grounded AI (RAG) - Milvus, shared embedding model, document ingestion."""

from lab_runner.config import Config
from lab_runner import defaults
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.kube_step import WaitForArgoCDAppsStep, WaitForReadyStep
from lab_runner.steps.git_step import CloneAndModifyStep
from lab_runner.steps.webhook_step import ConfigureS4WebhookStep, UploadDocumentToS4Step, WaitForS4BucketStep
from lab_runner.steps.verify_step import CheckPodRunningStep
from lab_runner.steps.mlflow_step import CreateMLflowPromptStep
from lab_runner.steps.helm_step import HelmInstallStep
from lab_runner.steps.rag_step import PinProdCollectionStep


class RAGModule(Module):
    @property
    def id(self) -> int:
        return 5

    @property
    def name(self) -> str:
        return "Grounded AI (RAG)"

    @property
    def dependencies(self) -> list[int]:
        return [4]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        test_ns = config.test_namespace
        u, d = config.username, config.cluster_domain

        steps: list[Step] = []

        # Vector databases: Milvus in canopy (Helm), test and prod (GitOps)
        steps.append(HelmInstallStep(
            release_name="milvus",
            chart=defaults.CHART_MILVUS,
            namespace=ns,
            values={},
            description="Install Milvus in canopy",
        ))
        steps.append(WaitForReadyStep(
            label="app.kubernetes.io/instance=milvus,component=standalone",
            namespace=ns,
            timeout=600,
            description="Wait for Milvus ready in canopy",
        ))
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={
                "canopy/test/milvus/config.yaml": defaults.milvus_config_yaml(),
                "canopy/prod/milvus/config.yaml": defaults.milvus_config_yaml(),
            },
            commit_message="📊 ADD - Milvus test & prod vector databases 📊",
            verify_repo="genaiops-gitops",
            verify_file="canopy/test/milvus/config.yaml",
            description="Add Milvus configs for test and prod",
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["milvus-test", "milvus-prod"],
            namespace=toolings_ns,
            timeout=600,
            description="Wait for Milvus deployed in test and prod",
        ))

        # Documents bucket in S4
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={"toolings/s4/config.yaml": defaults.s4_documents_config_yaml()},
            commit_message="🪣 ADD - document bucket 🪣",
            verify_repo="genaiops-gitops",
            verify_file="toolings/s4/config.yaml",
            verify_content="documents",
            description="Add documents bucket to S4 tooling config",
        ))

        # information-search prompt (prod alias) and the RAG feature in test and prod
        steps.append(CreateMLflowPromptStep(
            name=defaults.INFORMATION_SEARCH_PROMPT_NAME,
            template=defaults.INFORMATION_SEARCH_PROMPT,
            namespace=toolings_ns,
            aliases=["prod"],
            commit_message="Production information-search prompt",
            description=f"Register '{defaults.INFORMATION_SEARCH_PROMPT_NAME}' prompt in {toolings_ns} MLflow (alias: prod)",
        ))
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={
                "canopy/test/backend/config.yaml": defaults.gitops_test_backend_rag_config_yaml(u, d),
                "canopy/prod/backend/config.yaml": defaults.gitops_prod_backend_rag_config_yaml(u, d),
            },
            commit_message="🔨 RAG feature added 🔨",
            verify_repo="genaiops-gitops",
            verify_file="canopy/test/backend/config.yaml",
            verify_content="milvus_uri",
            description="Enable information-search in test and prod backend",
        ))

        # RAG evals
        steps.append(CloneAndModifyStep(
            repo_url=config.evals_repo_url,
            modifications={
                "information-search/information_search_tests.yaml": defaults.evals_information_search_test_yaml(),
                "information-search/judge_prompt.txt": defaults.evals_information_search_judge_prompt(),
            },
            commit_message="🥼 RAG eval added 🥼",
            verify_repo="evals",
            verify_file="information-search/information_search_tests.yaml",
            description="Add information-search eval test files",
        ))

        # End to end: document ingestion pipeline triggered by the S4 documents bucket
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={
                "toolings/doc-ingestion-pipeline/config.yaml": defaults.doc_ingestion_pipeline_config_yaml(u, d),
            },
            commit_message="🦁 RAG doc ingestion pipeline added 🦁",
            verify_repo="genaiops-gitops",
            verify_file="toolings/doc-ingestion-pipeline/config.yaml",
            description="Add doc ingestion pipeline to toolings",
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["doc-ingestion-pipeline"],
            namespace=toolings_ns,
            timeout=300,
            description="Wait for doc ingestion pipeline deployed",
        ))
        # Promote new collections to prod with a PR once they pass the evals in test
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={
                "toolings/evaluation-pipeline/config.yaml": defaults.evals_pipeline_config_yaml(
                    u, d, collection_promotion=True),
            },
            commit_message="🚀 Promote new collections to prod with a PR 🚀",
            verify_repo="genaiops-gitops",
            verify_file="toolings/evaluation-pipeline/config.yaml",
            verify_content="collectionPromotion",
            description="Enable collection promotion in the evaluation pipeline",
        ))
        steps.append(CheckPodRunningStep(
            label="eventlistener=canopy-doc-ingestion-event-listener",
            namespace=toolings_ns,
            description="Wait for doc-ingestion EventListener pod ready",
        ))
        steps.append(WaitForS4BucketStep(
            bucket="documents",
            description="Wait for the S4 documents bucket",
        ))
        steps.append(ConfigureS4WebhookStep(
            bucket="documents",
            webhook_id="doc-ingestion-webhook",
            endpoint_url=f"http://el-canopy-doc-ingestion-event-listener.{toolings_ns}.svc.cluster.local:8080",
            events=["s3:ObjectCreated:*"],
            description="Configure S4 webhook: documents → doc ingestion pipeline",
        ))
        steps.append(UploadDocumentToS4Step(
            bucket="documents",
            doc_filename="biotechnology-syllabus-240-ects.pdf",
            description="Upload PDF to S4 documents bucket",
        ))

        # The pipeline ingests into test and prod; prod gets pinned to that collection
        steps.append(PinProdCollectionStep(
            render_config=defaults.gitops_prod_backend_rag_config_yaml,
            description="Pin prod backend to the ingested collection",
        ))

        return steps
