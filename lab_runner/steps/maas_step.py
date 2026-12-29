"""Models-as-a-Service steps: API keys for Canopy, plain or sealed into Git."""

import json
import shutil
import subprocess
import time

import requests
import urllib3
import yaml

from lab_runner.clients import openshift as oc
from lab_runner.clients.git import GitOps
from lab_runner.clients.gitea import GiteaClient
from lab_runner.config import Config
from lab_runner.steps.base import Step, StepResult

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def create_api_key(config: Config, name: str, subscription: str, timeout: int = 300) -> str:
    """Create a MaaS API key with the student's OpenShift login, like the dashboard does.

    Right after Argo CD syncs a subscription, MaaS may not know it yet, so retry for a while.
    """
    token = subprocess.run(["oc", "whoami", "-t"], capture_output=True, text=True, check=True).stdout.strip()
    url = f"{config.maas_url}/maas-api/v1/api-keys"
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        r = requests.post(
            url,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            data=json.dumps({"name": name, "subscription": subscription}),
            verify=False,
            timeout=30,
        )
        if r.ok:
            key = r.json().get("key", "")
            if key:
                return key
        last = f"{r.status_code} {r.text[:200]}"
        time.sleep(15)
    raise RuntimeError(f"could not create MaaS API key for subscription {subscription}: {last}")


def _secret_manifest(name: str, key: str, namespace: str | None = None) -> str:
    meta = {"name": name}
    if namespace:
        meta["namespace"] = namespace
    return yaml.safe_dump({
        "apiVersion": "v1",
        "kind": "Secret",
        "type": "Opaque",
        "metadata": meta,
        "stringData": {"api_key": key},
    })


class CreateMaaSKeySecretStep(Step):
    """Chapter 11: create Canopy's API key and keep it in a Secret (canopy-maas-key / api_key)."""

    def __init__(self, subscription: str, key_name: str, namespace: str,
                 secret_name: str = "canopy-maas-key", description: str | None = None):
        self.subscription = subscription
        self.key_name = key_name
        self.namespace = namespace
        self.secret_name = secret_name
        self.description = description or f"Create MaaS API key '{key_name}' into Secret {secret_name}"
        self.active_description = f"Creating MaaS API key {key_name}..."

    def verify(self, config: Config) -> bool:
        return oc.resource_exists("secret", self.secret_name, self.namespace)

    def run(self, config: Config) -> StepResult:
        try:
            key = create_api_key(config, self.key_name, self.subscription)
            oc.apply(_secret_manifest(self.secret_name, key), namespace=self.namespace)
            return StepResult.success(f"Secret {self.secret_name} created in {self.namespace}")
        except Exception as e:
            return StepResult.failed(str(e))


class SealMaaSKeyToGitStep(Step):
    """Chapter 11 (take it to prod): create a key, seal it for the test namespace and put it in Git.

    Writes canopy/test/sealed-secrets/config.yaml for the redhat-cop helper-sealed-secrets chart.
    Needs the kubeseal CLI.
    """

    CONFIG_PATH = "canopy/test/sealed-secrets/config.yaml"

    def __init__(self, subscription: str, key_name: str, target_namespace: str,
                 secret_name: str = "canopy-maas-key", description: str | None = None):
        self.subscription = subscription
        self.key_name = key_name
        self.target_namespace = target_namespace
        self.secret_name = secret_name
        self.description = description or "Seal the Canopy test API key into Git"
        self.active_description = "Sealing the Canopy test API key..."

    def verify(self, config: Config) -> bool:
        client = GiteaClient(config.gitea_url, config.username, config.password)
        content = client.get_file(config.username, "genaiops-gitops", self.CONFIG_PATH)
        return bool(content) and self.secret_name in content

    def run(self, config: Config) -> StepResult:
        if not shutil.which("kubeseal"):
            return StepResult.failed("kubeseal CLI not found (needed to seal the API key)")
        try:
            key = create_api_key(config, self.key_name, self.subscription)
            sealed = subprocess.run(
                ["kubeseal", "-n", self.target_namespace,
                 "--controller-namespace", "ai501", "--controller-name", "sealed-secrets",
                 "-o", "yaml"],
                input=_secret_manifest(self.secret_name, key, self.target_namespace),
                capture_output=True, text=True, check=True, timeout=120,
            ).stdout
            encrypted = yaml.safe_load(sealed)["spec"]["encryptedData"]["api_key"]
        except subprocess.CalledProcessError as e:
            return StepResult.failed("kubeseal failed", output=e.stderr)
        except Exception as e:
            return StepResult.failed(str(e))

        content = f"""---
repo_url: https://github.com/redhat-cop/helm-charts.git
chart_path: charts/helper-sealed-secrets
target_revision: main
secrets:
  # Additional secrets can be added to this list when necessary
  - name: {self.secret_name}
    type: Opaque
    data:
      api_key: {encrypted}
"""
        git = GitOps(config.gitops_repo_url, config.username, config.password)
        try:
            git.clone()
            git.write_file(self.CONFIG_PATH, content)
            return StepResult.success(output=git.commit_and_push("🤫 ADD - sealed secret for API token 🤫"))
        except Exception as e:
            return StepResult.failed(str(e))
        finally:
            git.cleanup()
