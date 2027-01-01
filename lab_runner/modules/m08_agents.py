"""Module 8: Agents - calendar MCP server, MCP Gateway, student assistant."""

from lab_runner.config import Config
from lab_runner import defaults
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.helm_step import HelmInstallStep
from lab_runner.steps.kube_step import WaitForArgoCDAppsStep, WaitForReadyStep
from lab_runner.steps.git_step import CloneAndModifyStep
from lab_runner.steps.mlflow_step import CreateMLflowPromptStep
from lab_runner.steps.verify_step import CheckPodRunningStep, CheckAllPodsRunningStep


class AgentsModule(Module):
    @property
    def id(self) -> int:
        return 8

    @property
    def name(self) -> str:
        return "Agents"

    @property
    def dependencies(self) -> list[int]:
        return [7]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        test_ns = config.test_namespace
        u, d = config.username, config.cluster_domain

        steps: list[Step] = []

        # canopy: calendar system + its MCP server, and an MCP Gateway in front of calendar and weather
        steps.append(HelmInstallStep(
            release_name="canopy-mcp-calendar",
            chart=defaults.CHART_MCP_CALENDAR,
            namespace=ns,
            values=defaults.MCP_CALENDAR_VALUES,
            description="Install calendar app and MCP server in canopy",
        ))
        steps.append(WaitForReadyStep(
            label="mcp-server=canopy-calendar-mcp-server",
            namespace=ns,
            timeout=600,
            description="Wait for calendar MCP server ready in canopy",
        ))
        steps.append(HelmInstallStep(
            release_name="mcp-gateway",
            chart=defaults.CHART_MCP_GATEWAY,
            namespace=ns,
            values={"servers": defaults.MCP_GATEWAY_SERVERS},
            description="Install MCP Gateway in canopy (calendar + weather)",
        ))
        steps.append(WaitForReadyStep(
            label="app.kubernetes.io/name=mcp-gateway",
            namespace=ns,
            timeout=600,
            description="Wait for MCP Gateway ready in canopy",
        ))

        # student-assistant prompt, then the agent, calendar and gateway in test and prod
        steps.append(CreateMLflowPromptStep(
            name="student-assistant",
            template=defaults.STUDENT_ASSISTANT_PROMPT,
            namespace=toolings_ns,
            commit_message="Initial student-assistant prompt",
            description="Register 'student-assistant' prompt in toolings MLflow",
        ))
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={
                "canopy/test/backend/config.yaml": defaults.gitops_test_backend_agents_config_yaml(u, d),
                "canopy/test/calendar-mcp/config.yaml": defaults.calendar_mcp_config_yaml(),
                "canopy/prod/calendar-mcp/config.yaml": defaults.calendar_mcp_config_yaml(),
                "canopy/test/mcp-gateway/config.yaml": defaults.mcp_gateway_config_yaml(),
                "canopy/prod/mcp-gateway/config.yaml": defaults.mcp_gateway_config_yaml(),
            },
            commit_message="📆 Agent feature, Calendar MCP and MCP Gateway added 📆",
            verify_repo="genaiops-gitops",
            verify_file="canopy/test/mcp-gateway/config.yaml",
            description="Add agent, calendar MCP and MCP Gateway to test/prod",
        ))
        steps.append(WaitForArgoCDAppsStep(
            app_names=["calendar-mcp-test", "calendar-mcp-prod", "mcp-gateway-test", "mcp-gateway-prod", "backend-test"],
            namespace=toolings_ns,
            timeout=600,
            description="Wait for calendar MCP, MCP Gateway and backend deployed",
        ))

        # Evaluate agents: unit tests in the pipeline, end-to-end tests in the evals repo
        steps.append(CloneAndModifyStep(
            repo_url=config.gitops_repo_url,
            modifications={
                "toolings/evaluation-pipeline/config.yaml": defaults.evals_pipeline_config_yaml(u, d, unit_tests=True, collection_promotion=True),
            },
            commit_message="1️⃣ Enabled unit tests 1️⃣",
            verify_repo="genaiops-gitops",
            verify_file="toolings/evaluation-pipeline/config.yaml",
            verify_content="enableUnitTests",
            description="Enable unit tests in evaluation pipeline config",
        ))
        steps.append(CloneAndModifyStep(
            repo_url=config.evals_repo_url,
            modifications={
                "student-assistant/student_assistant_tests.yaml": defaults.evals_student_assistant_test_yaml(),
                "student-assistant/judge_prompt.txt": defaults.evals_student_assistant_judge_prompt(),
            },
            commit_message="🤖 Agent E2E tests added 🤖",
            verify_repo="evals",
            verify_file="student-assistant/student_assistant_tests.yaml",
            description="Add student-assistant eval test files",
        ))

        steps.append(CheckPodRunningStep(
            label="mcp-server=canopy-calendar-mcp-server",
            namespace=test_ns,
            description="Verify calendar MCP server running in test",
        ))
        steps.append(CheckPodRunningStep(
            label="app.kubernetes.io/name=mcp-gateway",
            namespace=test_ns,
            description="Verify MCP Gateway running in test",
        ))

        return steps
