"""Module 7: Honor Code - NeMo Guardrails in canopy, test and prod."""

from lab_runner.config import Config
from lab_runner import defaults
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.helm_step import HelmInstallStep, HelmUpgradeStep
from lab_runner.steps.kube_step import WaitForArgoCDAppsStep, WaitForReadyStep
from lab_runner.steps.git_step import CloneAndModifyStep
from lab_runner.steps.verify_step import CheckPodRunningStep


class GuardrailsModule(Module):
    @property
    def id(self) -> int:
        return 7

    @property
    def name(self) -> str:
        return "Guardrails"

    @property
    def dependencies(self) -> list[int]:
        return [6]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        test_ns = config.test_namespace
        u, d = config.username, config.cluster_domain

        steps: list[Step] = []

        # canopy: NeMo Guardrails from the Helm catalog, then send Canopy's chat through it
        steps.append(HelmInstallStep(
            release_name="nemo-guardrails-orchestrator",
            chart=defaults.CHART_NEMO_GUARDRAILS,
            namespace=ns,
            values={},
            description="Install NeMo Guardrails (nemo-guardrails-orchestrator) in canopy",
        ))
        steps.append(WaitForReadyStep(
            label="app=canopy-guardrails",
            namespace=ns,
            timeout=600,
            description="Wait for NeMo Guardrails ready in canopy",
        ))
        steps.append(HelmUpgradeStep(
            release_name="canopy-backend",
            chart=defaults.CHART_CANOPY_BACKEND,
            namespace=ns,
            values=defaults.CANOPY_GUARDRAILS_BLOCK,
            reuse_values=True,
            verify_key="guardrails.enabled",
            verify_value=True,
            description="Upgrade canopy-backend: chat through NeMo Guardrails",
        ))

        # test and prod
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={
                "canopy/test/nemo-guardrails-orchestrator/config.yaml": defaults.nemo_guardrails_config_yaml(),
                "canopy/prod/nemo-guardrails-orchestrator/config.yaml": defaults.nemo_guardrails_config_yaml(),
                "canopy/test/backend/config.yaml": defaults.gitops_test_backend_guardrails_config_yaml(u, d),
            },
            commit_message="🐡 NeMo Guardrails added 🐡",
            verify_repo="genaiops-gitops",
            verify_file="canopy/test/nemo-guardrails-orchestrator/config.yaml",
            description="Add NeMo Guardrails to test/prod and enable guardrails in test backend",
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["nemo-guardrails-orchestrator-test", "nemo-guardrails-orchestrator-prod"],
            namespace=toolings_ns,
            timeout=600,
            description="Wait for NeMo Guardrails deployed in test and prod",
        ))
        steps.append(CheckPodRunningStep(
            label="app=canopy-guardrails",
            namespace=test_ns,
            description="Verify NeMo Guardrails running in test",
        ))

        return steps
