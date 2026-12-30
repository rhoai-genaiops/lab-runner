"""Module 9: On-Prem Practicum - TinyLlama on CPU, Canopy (canopy env) switched to it."""

from lab_runner.config import Config
from lab_runner import defaults
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.helm_step import HelmUpgradeStep
from lab_runner.steps.kube_step import ApplyManifestStep, WaitForReadyStep


class OnPremModule(Module):
    @property
    def id(self) -> int:
        return 9

    @property
    def name(self) -> str:
        return "On-Prem Practicum"

    @property
    def dependencies(self) -> list[int]:
        return [8]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace

        steps: list[Step] = []

        # TinyLlama with the product vLLM CPU runtime (the dashboard steps of the chapter)
        steps.append(ApplyManifestStep(
            manifest=defaults.tinyllama_manifests(ns),
            namespace=ns,
            resource_type="inferenceservice",
            resource_name="tinyllama",
            description="Apply TinyLlama Secret, ServingRuntime & InferenceService",
        ))
        steps.append(WaitForReadyStep(
            label="serving.kserve.io/inferenceservice=tinyllama",
            namespace=ns,
            timeout=900,
            description="Wait for TinyLlama predictor ready",
        ))

        # Canopy in canopy: summaries and guardrails on TinyLlama
        steps.append(HelmUpgradeStep(
            release_name="canopy-backend",
            chart=defaults.CHART_CANOPY_BACKEND,
            namespace=ns,
            values=defaults.TINYLLAMA_BACKEND_VALUES,
            reuse_values=True,
            verify_key="summarization.model",
            verify_value="tinyllama",
            description="Upgrade canopy-backend: summarization on TinyLlama",
        ))
        steps.append(HelmUpgradeStep(
            release_name="nemo-guardrails-orchestrator",
            chart=defaults.CHART_NEMO_GUARDRAILS,
            namespace=ns,
            values=defaults.TINYLLAMA_GUARDRAILS_VALUES,
            reuse_values=True,
            verify_key="llm.model",
            verify_value="tinyllama",
            description="Upgrade nemo-guardrails-orchestrator: NeMo calls TinyLlama",
        ))

        return steps
