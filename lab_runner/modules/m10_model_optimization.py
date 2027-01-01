"""Module 10: Model Optimization - Canopy on the FP8 model (canopy and test)."""

from lab_runner.config import Config
from lab_runner import defaults
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.helm_step import HelmUpgradeStep
from lab_runner.steps.kube_step import WaitForArgoCDAppsStep
from lab_runner.steps.git_step import CloneAndModifyStep


class ModelOptimizationModule(Module):
    @property
    def id(self) -> int:
        return 10

    @property
    def name(self) -> str:
        return "Model Optimization"

    @property
    def dependencies(self) -> list[int]:
        return [8]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        u, d = config.username, config.cluster_domain

        steps: list[Step] = []

        # canopy
        steps.append(HelmUpgradeStep(
            release_name="canopy-backend",
            chart=defaults.CHART_CANOPY_BACKEND,
            namespace=ns,
            values=defaults.FP8_BACKEND_VALUES,
            reuse_values=True,
            verify_key="summarization.model",
            verify_value="llama32-fp8",
            description="Upgrade canopy-backend: summarization on FP8",
        ))
        steps.append(HelmUpgradeStep(
            release_name="nemo-guardrails-orchestrator",
            chart=defaults.CHART_NEMO_GUARDRAILS,
            namespace=ns,
            values=defaults.FP8_GUARDRAILS_VALUES,
            reuse_values=True,
            verify_key="llm.model",
            verify_value="llama32-fp8",
            description="Upgrade nemo-guardrails-orchestrator: NeMo calls FP8",
        ))

        # test
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={
                "canopy/test/backend/config.yaml": defaults.gitops_test_backend_fp8_config_yaml(u, d),
                "canopy/test/nemo-guardrails-orchestrator/config.yaml": defaults.nemo_guardrails_config_yaml(
                    "llama32-fp8", defaults.LLAMA32_FP8_URL
                ),
            },
            commit_message="🏦 Switch to FP8 🏦",
            verify_repo="genaiops-gitops",
            verify_file="canopy/test/backend/config.yaml",
            verify_content="llama32-fp8",
            description="Switch test backend and guardrails to FP8",
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["backend-test", "nemo-guardrails-orchestrator-test"],
            namespace=toolings_ns,
            timeout=300,
            description="Wait for backend and guardrails redeployed in test",
        ))

        return steps
