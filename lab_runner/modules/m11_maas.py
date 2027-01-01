"""Module 11: Models-as-a-Service - subscriptions, API keys, Canopy through the MaaS gateway."""

from lab_runner.config import Config
from lab_runner import defaults
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.git_step import CloneAndModifyStep
from lab_runner.steps.helm_step import HelmUpgradeStep
from lab_runner.steps.kube_step import WaitForArgoCDAppsStep
from lab_runner.steps.maas_step import CreateMaaSKeySecretStep, SealMaaSKeyToGitStep
from lab_runner.steps.verify_step import CheckResourceExistsStep


class MaaSModule(Module):
    @property
    def id(self) -> int:
        return 11

    @property
    def name(self) -> str:
        return "MaaS"

    @property
    def dependencies(self) -> list[int]:
        return [10]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        test_ns = config.test_namespace
        u, d = config.username, config.cluster_domain

        steps: list[Step] = []

        # Govern access: the student's own subscription (chart defaults: both Llama models)
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={"toolings/maas-subscription/config.yaml": defaults.maas_subscription_config_yaml(u)},
            commit_message="🎟️ Request a MaaS subscription 🎟️",
            verify_repo="genaiops-gitops",
            verify_file="toolings/maas-subscription/config.yaml",
            description="Request a MaaS subscription through GitOps",
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["maas-subscription"],
            namespace=toolings_ns,
            timeout=300,
            description="Wait for the MaaS subscription synced",
        ))

        # Canopy integration (canopy): a key for Canopy, NeMo and the backend through MaaS
        steps.append(CreateMaaSKeySecretStep(
            subscription=f"{u}-canopy",
            key_name="canopy-experiments",
            namespace=ns,
            description="Create API key 'canopy-experiments' into Secret canopy-maas-key (canopy)",
        ))
        steps.append(HelmUpgradeStep(
            release_name="nemo-guardrails-orchestrator",
            chart=defaults.CHART_NEMO_GUARDRAILS,
            namespace=ns,
            values=defaults.maas_guardrails_values(d),
            reuse_values=True,
            verify_key="llm.model",
            verify_value=defaults.MAAS_FP8_MODEL,
            description="Upgrade nemo-guardrails-orchestrator: NeMo calls the model through MaaS",
        ))
        steps.append(HelmUpgradeStep(
            release_name="canopy-backend",
            chart=defaults.CHART_CANOPY_BACKEND,
            namespace=ns,
            values=defaults.maas_backend_values(d),
            reuse_values=True,
            verify_key="summarization.model",
            verify_value=defaults.MAAS_FP8_MODEL,
            description="Upgrade canopy-backend: summarization through MaaS",
        ))

        # Take it to prod: a subscription for test, its key sealed into Git, test through MaaS
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={"toolings/maas-subscription-test/config.yaml": defaults.maas_subscription_test_config_yaml(u)},
            commit_message="🎟️ MaaS subscription for Canopy test",
            verify_repo="genaiops-gitops",
            verify_file="toolings/maas-subscription-test/config.yaml",
            description="Request the Canopy test subscription",
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["maas-subscription-test"],
            namespace=toolings_ns,
            timeout=300,
            description="Wait for the test subscription synced",
        ))
        steps.append(SealMaaSKeyToGitStep(
            subscription=f"{u}-canopy-test",
            key_name="canopy-test",
            target_namespace=test_ns,
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["sealed-secrets-test"],
            namespace=toolings_ns,
            timeout=300,
            description="Wait for the sealed secret synced to test",
        ))
        steps.append(CheckResourceExistsStep(
            resource_type="secret",
            name="canopy-maas-key",
            namespace=test_ns,
            description="Verify Secret canopy-maas-key in test",
        ))
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={
                "canopy/test/nemo-guardrails-orchestrator/config.yaml": defaults.nemo_guardrails_config_yaml(
                    defaults.MAAS_FP8_MODEL, f'"https://maas.{d}/v1"', api_key_secret=True
                ),
                "canopy/test/backend/config.yaml": defaults.gitops_test_backend_maas_config_yaml(u, d),
            },
            commit_message="🎄 Canopy test goes through MaaS 🎄",
            verify_repo="genaiops-gitops",
            verify_file="canopy/test/backend/config.yaml",
            verify_content="modelApiKey",
            description="Point test backend and guardrails at MaaS",
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["backend-test", "nemo-guardrails-orchestrator-test"],
            namespace=toolings_ns,
            timeout=300,
            description="Wait for backend and guardrails redeployed in test",
        ))

        return steps
