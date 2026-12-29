"""Module 12: Fine-Tuning - publish the Socratic tutor through MaaS and add it to Canopy test.

The fine-tuning itself (synthetic data, LoRA training, saving the model as an image in the
internal registry) happens in the chapter's notebooks. The runner starts from that image.
"""

from lab_runner.config import Config
from lab_runner import defaults
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.git_step import CloneAndModifyStep
from lab_runner.steps.kube_step import WaitForArgoCDAppsStep
from lab_runner.steps.mlflow_step import CreateMLflowPromptStep
from lab_runner.steps.verify_step import CheckResourceExistsStep


class FineTuningModule(Module):
    @property
    def id(self) -> int:
        return 12

    @property
    def name(self) -> str:
        return "Fine-Tuning"

    @property
    def dependencies(self) -> list[int]:
        return [11]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        u, d = config.username, config.cluster_domain

        steps: list[Step] = []

        # Notebook 4-save-model.ipynb pushes the model to <user>-canopy/socratic-model
        steps.append(CheckResourceExistsStep(
            resource_type="imagestream",
            name="socratic-model",
            namespace=ns,
            description="Verify the fine-tuned model image exists (run the chapter 12 notebooks first)",
        ))

        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={"toolings/socratic-model/config.yaml": defaults.socratic_model_config_yaml(u)},
            commit_message="🧑‍🏫 Publish the Socratic tutor through MaaS",
            verify_repo="genaiops-gitops",
            verify_file="toolings/socratic-model/config.yaml",
            description="Publish the Socratic tutor through MaaS (maas-model chart)",
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["socratic-model"],
            namespace=toolings_ns,
            timeout=900,
            description="Wait for the socratic-model served on CPU",
        ))
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={
                "toolings/maas-subscription-test/config.yaml": defaults.maas_subscription_test_config_yaml(u, socratic=True),
            },
            commit_message="🎟️ Socratic tutor in the test subscription",
            verify_repo="genaiops-gitops",
            verify_file="toolings/maas-subscription-test/config.yaml",
            verify_content="socratic-model",
            description="Add the socratic-model to the test subscription",
        ))

        steps.append(CreateMLflowPromptStep(
            name="socratic-tutor",
            template=defaults.SOCRATIC_TUTOR_PROMPT,
            namespace=toolings_ns,
            commit_message="Initial socratic-tutor prompt",
            description="Register 'socratic-tutor' prompt in toolings MLflow",
        ))
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={"canopy/test/backend/config.yaml": defaults.gitops_test_backend_socratic_config_yaml(u, d)},
            commit_message="🤔 Add the Socratic Tutor feature 🤔",
            verify_repo="genaiops-gitops",
            verify_file="canopy/test/backend/config.yaml",
            verify_content="socratic-tutor",
            description="Add the Socratic Tutor feature to the test backend",
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["backend-test"],
            namespace=toolings_ns,
            timeout=300,
            description="Wait for backend-test redeployed",
        ))

        return steps
