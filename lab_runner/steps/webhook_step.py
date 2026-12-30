"""Gitea and S4 webhook creation steps."""

import time

import requests as req
import urllib3

from lab_runner.clients.gitea import GiteaClient
from lab_runner.clients import openshift as oc
from lab_runner.config import Config
from lab_runner.steps.base import Step, StepResult


_S4_SECRET = "s4-credentials"
_S4_KEYS = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "UI_USERNAME", "UI_PASSWORD")


def _get_s4_credentials(namespace: str) -> dict[str, str] | None:
    """Read S3 keys and UI login from the s4-credentials secret (created by deploy-lab)."""
    values = {k: oc.get_secret_value(_S4_SECRET, k, namespace) for k in _S4_KEYS}
    if not all(values.values()):
        return None
    return values  # type: ignore[return-value]

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class CreateGiteaWebhookStep(Step):
    """Create a webhook on a Gitea repository."""

    def __init__(
        self,
        repo_name: str,
        target_url: str,
        events: list[str] | None = None,
        description: str | None = None,
    ):
        self.repo_name = repo_name
        self.target_url = target_url
        self.events = events or ["push"]
        self.description = description or f"Create webhook on '{repo_name}'"
        self.active_description = f"Creating webhook on {repo_name}..."

    def verify(self, config: Config) -> bool:
        client = GiteaClient(config.gitea_url, config.username, config.password)
        return client.webhook_exists(config.username, self.repo_name, self.target_url)

    def run(self, config: Config) -> StepResult:
        client = GiteaClient(config.gitea_url, config.username, config.password)
        try:
            if client.webhook_exists(config.username, self.repo_name, self.target_url):
                return StepResult.skipped("Webhook already exists")
            result = client.create_webhook(
                config.username,
                self.repo_name,
                self.target_url,
                events=self.events,
            )
            return StepResult.success(output=str(result))
        except Exception as e:
            return StepResult.failed(str(e))


class ConfigureS4WebhookStep(Step):
    """Configure an S4 bucket notification (webhook) via the S4 REST API.

    Steps performed:
      1. Log in to the S4 web UI API to get a JWT
      2. Read the bucket's current notifications
      3. Add (or replace) the entry with this id and PUT the list back

    S4 applies notifications immediately, no restart is needed.
    """

    def __init__(
        self,
        bucket: str,
        webhook_id: str,
        endpoint_url: str,
        events: list[str] | None = None,
        description: str | None = None,
    ):
        self.bucket = bucket
        self.webhook_id = webhook_id
        self.endpoint_url = endpoint_url
        self.events = events or ["s3:ObjectCreated:*"]
        self.description = description or (
            f"Configure S4 webhook '{webhook_id}' on '{bucket}'"
        )
        self.active_description = f"Configuring S4 webhook {webhook_id}..."

    def _ui_url(self, config: Config) -> str:
        return f"https://s4-{config.toolings_namespace}.{config.cluster_domain}"

    def _login(self, ui_url: str, username: str, password: str) -> tuple[str | None, str]:
        try:
            resp = req.post(
                f"{ui_url}/api/auth/login",
                json={"username": username, "password": password},
                verify=False,
                timeout=30,
            )
        except Exception as e:
            return None, f"Connection error: {e}"
        if resp.status_code != 200:
            return None, f"HTTP {resp.status_code}: {resp.text[:200]}"
        return resp.json().get("token"), ""

    def verify(self, config: Config) -> bool:
        return False  # Always run — cheap and idempotent

    def run(self, config: Config) -> StepResult:
        ui = self._ui_url(config)

        creds = _get_s4_credentials(config.toolings_namespace)
        if not creds:
            return StepResult.failed("Could not read S4 login from the s4-credentials secret")
        username, password = creds["UI_USERNAME"], creds["UI_PASSWORD"]

        # 1. Login (retry while S4 is still starting)
        token, login_err = None, ""
        for _ in range(6):
            token, login_err = self._login(ui, username, password)
            if token:
                break
            time.sleep(5)
        if not token:
            return StepResult.failed(f"S4 login failed: {login_err}")
        headers = {"Authorization": f"Bearer {token}"}

        # 2. Current notifications for the bucket
        resp = req.get(f"{ui}/api/notifications/{self.bucket}", headers=headers, verify=False, timeout=30)
        if resp.status_code != 200:
            return StepResult.failed(
                f"Read bucket notifications failed: {resp.status_code} {resp.text}"
            )
        current = [n for n in resp.json().get("notifications", []) if n.get("id") != self.webhook_id]

        # 3. Replace the list with ours added
        current.append({
            "id": self.webhook_id,
            "endpoint": self.endpoint_url,
            "events": self.events,
        })
        resp = req.put(
            f"{ui}/api/notifications/{self.bucket}",
            headers=headers,
            json={"notifications": current},
            verify=False,
            timeout=30,
        )
        if resp.status_code != 200:
            return StepResult.failed(
                f"Set bucket notifications failed: {resp.status_code} {resp.text}"
            )

        return StepResult.success()


class WaitForS4BucketStep(Step):
    """Wait until a bucket exists in the toolings S4.

    Buckets are added through GitOps (the S4 chart's bucket job runs on Argo CD sync), so they
    show up a little after the config push. A notification saved before its bucket exists never
    takes effect, and uploads fail with NoSuchBucket.
    """

    def __init__(self, bucket: str, timeout: int = 600, description: str | None = None):
        self.bucket = bucket
        self.timeout = timeout
        self.description = description or f"Wait for S4 bucket '{bucket}'"
        self.active_description = f"Waiting for S4 bucket {bucket}..."

    def verify(self, config: Config) -> bool:
        return False  # Always check

    def run(self, config: Config) -> StepResult:
        import boto3
        from botocore.config import Config as BotoConfig

        creds = _get_s4_credentials(config.toolings_namespace)
        if not creds:
            return StepResult.failed("Could not read S3 keys from the s4-credentials secret")
        s3 = boto3.client(
            "s3",
            endpoint_url=f"https://s4-api-{config.toolings_namespace}.{config.cluster_domain}",
            aws_access_key_id=creds["AWS_ACCESS_KEY_ID"],
            aws_secret_access_key=creds["AWS_SECRET_ACCESS_KEY"],
            region_name="us-east-1",
            config=BotoConfig(signature_version="s3v4"),
            verify=False,
        )
        deadline = time.time() + self.timeout
        last_err = ""
        while time.time() < deadline:
            try:
                s3.head_bucket(Bucket=self.bucket)
                return StepResult.success(output=f"Bucket {self.bucket} exists")
            except Exception as e:
                last_err = str(e)
            time.sleep(10)
        return StepResult.failed(f"Bucket {self.bucket} not found after {self.timeout}s: {last_err}")


class UploadDocumentToS4Step(Step):
    """Download a PDF from the RDU website and upload it to an S4 bucket.

    Uses the S4 S3 API (Route s4-api) directly via boto3 for reliable uploads.
    This triggers the document ingestion pipeline if a webhook is configured
    on the bucket for PUT events.
    """

    def __init__(
        self,
        bucket: str,
        doc_filename: str,
        description: str | None = None,
    ):
        self.bucket = bucket
        self.doc_filename = doc_filename
        self.description = description or f"Upload {doc_filename} to S4 '{bucket}'"
        self.active_description = f"Uploading {doc_filename}..."

    def verify(self, config: Config) -> bool:
        return False  # Always run

    def run(self, config: Config) -> StepResult:
        import boto3
        from botocore.config import Config as BotoConfig

        creds = _get_s4_credentials(config.toolings_namespace)
        if not creds:
            return StepResult.failed("Could not read S3 keys from the s4-credentials secret")

        # 1. Download PDF from RDU website
        rdu_url = f"https://rdu-website-ai501.{config.cluster_domain}/{self.doc_filename}"
        try:
            dl = req.get(rdu_url, verify=False, timeout=30)
        except Exception as e:
            return StepResult.failed(f"Failed to download {self.doc_filename}: {e}")
        if dl.status_code != 200:
            return StepResult.failed(
                f"Failed to download {self.doc_filename}: HTTP {dl.status_code}"
            )
        pdf_content = dl.content

        # 2. Upload to S4 via the S3 API
        s3_url = f"https://s4-api-{config.toolings_namespace}.{config.cluster_domain}"
        try:
            s3 = boto3.client(
                "s3",
                endpoint_url=s3_url,
                aws_access_key_id=creds["AWS_ACCESS_KEY_ID"],
                aws_secret_access_key=creds["AWS_SECRET_ACCESS_KEY"],
                region_name="us-east-1",
                config=BotoConfig(signature_version="s3v4"),
                verify=False,
            )
            s3.put_object(
                Bucket=self.bucket,
                Key=self.doc_filename,
                Body=pdf_content,
                ContentType="application/pdf",
            )
        except Exception as e:
            return StepResult.failed(f"S3 upload failed: {e}")

        return StepResult.success(output=f"Uploaded {self.doc_filename}")
