"""Default values, prompts, and file templates for lab modules.

Everything here mirrors the lab instructions (lab-instructions, OpenShift 5 / OpenShift AI 3.6).
When a snippet changes in the instructions, change it here too.
"""

import os

# ── Chart sources ──────────────────────────────────────────────────────

HELMCHARTS_REPO = "https://github.com/rhoai-genaiops/genaiops-helmcharts.git"

# Branch of the rhoai-genaiops chart repos (genaiops-helmcharts, frontend, backend, mcp).
# Used for the Helm installs in canopy AND as the ApplicationSets' default targetRevision,
# so canopy, test and prod run the same charts. Override for testing a branch, e.g.
# LAB_RUNNER_CHARTS_REF=ocp5-rhoai36.
CHARTS_REF = os.environ.get("LAB_RUNNER_CHARTS_REF", "main")

CHART_CANOPY_UI = "frontend/chart"
CHART_CANOPY_BACKEND = "backend/chart"
CHART_S4 = "charts/s4"
CHART_DSPA = "charts/dspa"
CHART_MILVUS = "charts/milvus"
CHART_NEMO_GUARDRAILS = "charts/nemo-guardrails-orchestrator"
CHART_MCP_GATEWAY = "charts/mcp-gateway"
CHART_MCP_CALENDAR = "mcp/mcp-calendar-app/helm"

# ── Models (OpenShift AI LLMInferenceServices in ai501, HTTPS with service CA) ──

LLAMA32_URL = "https://llama-32-kserve-workload-svc.ai501.svc.cluster.local:8000/v1"
LLAMA32_FP8_URL = "https://llama-32-fp8-kserve-workload-svc.ai501.svc.cluster.local:8000/v1"
LLAMA32_BASE = "https://llama-32-kserve-workload-svc.ai501.svc.cluster.local:8000"
TINYLLAMA_URL = "http://tinyllama-predictor:8080/v1"
MAAS_FP8_MODEL = "publishers/ai501/models/llama32-fp8"
MCP_GATEWAY_URL = "http://mcp-gateway-data-science-gateway-class:8080/mcp"

# ── Module 2: Linguistics ──────────────────────────────────────────────

SYSTEM_PROMPT = "Summarize the following text clearly and concisely."
MLFLOW_PROMPT_NAME = "summarization"
INFORMATION_SEARCH_PROMPT = "You are a helpful assistant specializing in document intelligence and academic content analysis."
INFORMATION_SEARCH_PROMPT_NAME = "information-search"
MODEL_NAME = "llama32"

CANOPY_UI_VALUES = {
    "MLFLOW_PROMPT_NAME": MLFLOW_PROMPT_NAME,
    "MODEL_NAME": MODEL_NAME,
    "LLM_ENDPOINT": "",  # set dynamically: https://llama32-ai501.<CLUSTER_DOMAIN>
    "image": {"name": "canopy-ui", "tag": "simple-0.5"},
}

# ── Module 3: Scale 101 ───────────────────────────────────────────────

CANOPY_UI_TAG = "0.13"

CANOPY_BACKEND_VALUES = {
    "summarization": {
        "enabled": True,
        "model": "llama32",
        "endpoint": LLAMA32_URL,
        "mlflow_prompt_version": "latest",
        "mlflow_prompt": MLFLOW_PROMPT_NAME,
    },
}

CANOPY_UI_UPGRADE_VALUES_M03 = {
    "MLFLOW_PROMPT_NAME": MLFLOW_PROMPT_NAME,
    "MODEL_NAME": MODEL_NAME,
    "LLM_ENDPOINT": "",  # set dynamically
    "BACKEND_ENDPOINT": "http://canopy-backend:8000",
    "image": {"name": "canopy-ui", "tag": CANOPY_UI_TAG},
}


# ── ApplicationSets (same as genaiops-gitops, with the placeholders filled in) ──

def _appset(kind: str, username: str, cluster_domain: str) -> str:
    """kind: toolings | test | prod"""
    gitops = f"https://gitea-gitea.{cluster_domain}/{username}/genaiops-gitops.git"
    if kind == "toolings":
        project, appset, files, name, namespace, prune = (
            "genaiops-toolings-project", "genaiops-toolings-appset", "toolings/**/config.yaml",
            "{{ .path.basename }}", f"{username}-toolings", "true")
        values = "              - $app-values/toolings/{{ .path.basename }}/config.yaml"
    else:
        project, appset, files, name, namespace, prune = (
            f"canopy-{kind}-project", f"canopy-{kind}-appset", f"canopy/{kind}/**/config.yaml",
            f"{{{{ .path.basename }}}}-{kind}", f"{username}-{kind}", "false")
        values = (f"              - '{{{{ .values_file | default (printf \"$app-values/canopy/{kind}/%s/config.yaml\" "
                  f".path.basename) }}}}'")
    return f"""---
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: {project}
spec:
  clusterResourceWhitelist:
  - group: '*'
    kind: '*'
  destinations:
  - namespace: '*'
    server: '*'
  sourceRepos:
  - '*'
---
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: {appset}
spec:
  goTemplate: true
  generators:
  - git:
      repoURL: "{gitops}"
      revision: main
      files:
      - path: {files}
  template:
    metadata:
      name: "{name}"
    spec:
      destination:
        server: https://kubernetes.default.svc
        namespace: {namespace}
      project: {project}
      sources:
        - ref: app-values
          repoURL: "{gitops}"
          targetRevision: main
        - helm:
            valueFiles:
{values}
          path: '{{{{ .chart_path }}}}'
          repoURL: '{{{{ .repo_url | default "{HELMCHARTS_REPO}" }}}}'
          targetRevision: '{{{{ .target_revision | default "{CHARTS_REF}" }}}}'
      syncPolicy:
        automated:
          prune: {prune}
          selfHeal: true
        syncOptions:
          - Validate=true
"""


def appset_toolings_yaml(username: str, cluster_domain: str) -> str:
    return _appset("toolings", username, cluster_domain)


def appset_test_yaml(username: str, cluster_domain: str) -> str:
    return _appset("test", username, cluster_domain)


def appset_prod_yaml(username: str, cluster_domain: str) -> str:
    return _appset("prod", username, cluster_domain)


def bootstrap_config_yaml(username: str) -> str:
    return f"""chart_path: charts/bootstrap
bindings: &binds
  - name: {username}
    kind: User
    role: admin
namespaces:
  - name: {username}-test
    bindings: *binds
  - name: {username}-prod
    bindings: *binds
"""


def s4_toolings_config_yaml() -> str:
    return """---
chart_path: charts/s4
buckets:
  - name: pipeline
  - name: test-results
"""


def backend_values_test_yaml() -> str:
    return f"""\
summarization:
  enabled: true
  model: llama32
  endpoint: "{LLAMA32_URL}"
  mlflow_prompt: {MLFLOW_PROMPT_NAME}
  mlflow_prompt_version: latest
"""


def backend_values_prod_yaml() -> str:
    return backend_values_test_yaml().replace("mlflow_prompt_version: latest", "mlflow_prompt_version: prod")


def _frontend_config_yaml() -> str:
    return f"""\
repo_url: https://github.com/rhoai-genaiops/frontend.git
chart_path: chart
BACKEND_ENDPOINT: "http://canopy-backend:8000"
image:
  name: "canopy-ui"
  tag: "{CANOPY_UI_TAG}"
"""


def gitops_test_frontend_config_yaml() -> str:
    return _frontend_config_yaml()


def gitops_prod_frontend_config_yaml() -> str:
    return _frontend_config_yaml()


# ── Backend configs in genaiops-gitops (canopy/<env>/backend/config.yaml) ──
# Built from the same blocks the chapters add one by one.

def _summarization(version: str, endpoint: str = LLAMA32_URL, model: str = "llama32") -> str:
    return f"""\
summarization:
  enabled: true
  endpoint: "{endpoint}"
  model: {model}
  mlflow_prompt: {MLFLOW_PROMPT_NAME}
  mlflow_prompt_version: {version}
"""


def _information_search(env: str, version: str, vector_db_id: str,
                        endpoint: str = LLAMA32_URL, model: str = "llama32") -> str:
    return f"""\
information-search:
  enabled: true
  endpoint: "{endpoint}"
  model: {model}
  milvus_uri: "http://milvus-{env}:19530"
  vector_db_id: {vector_db_id}
  mlflow_prompt: information-search
  mlflow_prompt_version: {version}
"""


# Test follows the `latest` alias of the doc-ingestion pipeline; prod is pinned to a collection.
# Until the pipeline has run, prod points at the collection of the chapter's manual KFP run;
# module 5 then pins it to the pipeline's genaiops_<timestamp> collection.
TEST_VECTOR_DB = "latest"
PROD_VECTOR_DB = "docling_vector_db_genaiops"

FEEDBACK_AB_OFF = """\
feedback:
  enabled: false
ab_testing:
  enabled: false
  mlflow_prompt_b_version: latest
"""


def _guardrails(model: str = "llama32") -> str:
    return f"""\
guardrails:
  enabled: true
  endpoint: http://canopy-guardrails/v1
  model: {model}
  config: canopy-guardrails
"""


def _student_assistant(endpoint: str = LLAMA32_URL, model: str = "llama32") -> str:
    return f"""\
student-assistant:
  enabled: true
  endpoint: "{endpoint}"
  model: {model}
  temperature: 0.1
  vector_db_id: latest
  mcp_url: "{MCP_GATEWAY_URL}"
  mlflow_prompt: student-assistant
  mlflow_prompt_version: latest
"""


MODEL_API_KEY = """\
modelApiKey:
  secretName: canopy-maas-key
  key: api_key
"""


def _socratic_tutor(username: str, cluster_domain: str) -> str:
    return f"""\
socratic-tutor:
  enabled: true
  endpoint: "https://maas.{cluster_domain}/v1"
  model: publishers/{username}-toolings/models/socratic-model
  mlflow_prompt: socratic-tutor
  mlflow_prompt_version: latest
  temperature: 0.9
  max_tokens: 1500
"""


def _backend(username: str, cluster_domain: str, *blocks: str) -> str:
    return f"""---
repo_url: https://gitea-gitea.{cluster_domain}/{username}/backend
chart_path: chart
""" + "".join(blocks)


def gitops_test_backend_config_yaml(username: str, cluster_domain: str) -> str:
    """Chapter 3."""
    return _backend(username, cluster_domain, _summarization("latest"))


def gitops_prod_backend_config_yaml(username: str, cluster_domain: str) -> str:
    """Chapter 3."""
    return _backend(username, cluster_domain, _summarization("prod"))


def gitops_test_backend_rag_config_yaml(username: str, cluster_domain: str) -> str:
    """Chapter 5: information-search in test."""
    return _backend(username, cluster_domain, _summarization("latest"),
                    _information_search("test", "latest", TEST_VECTOR_DB))


def gitops_prod_backend_rag_config_yaml(username: str, cluster_domain: str,
                                        vector_db_id: str = PROD_VECTOR_DB) -> str:
    """Chapter 5: information-search in prod."""
    return _backend(username, cluster_domain, _summarization("prod"),
                    _information_search("prod", "prod", vector_db_id))


def gitops_test_backend_observability_config_yaml(username: str, cluster_domain: str) -> str:
    """Chapter 6 end state: feedback and A/B testing tried out, then switched off again."""
    return _backend(username, cluster_domain, _summarization("latest"),
                    _information_search("test", "latest", TEST_VECTOR_DB), FEEDBACK_AB_OFF)


def gitops_test_backend_guardrails_config_yaml(username: str, cluster_domain: str) -> str:
    """Chapter 7: the chat goes through NeMo Guardrails."""
    return _backend(username, cluster_domain, _summarization("latest"),
                    _information_search("test", "latest", TEST_VECTOR_DB), FEEDBACK_AB_OFF,
                    _guardrails())


def gitops_test_backend_agents_config_yaml(username: str, cluster_domain: str) -> str:
    """Chapter 8: student assistant through the MCP Gateway."""
    return _backend(username, cluster_domain, _summarization("latest"),
                    _information_search("test", "latest", TEST_VECTOR_DB), FEEDBACK_AB_OFF,
                    _guardrails(), _student_assistant())


def gitops_test_backend_fp8_config_yaml(username: str, cluster_domain: str) -> str:
    """Chapter 10: every feature on the FP8 model."""
    fp8 = {"endpoint": LLAMA32_FP8_URL, "model": "llama32-fp8"}
    return _backend(username, cluster_domain, _summarization("latest", **fp8),
                    _information_search("test", "latest", TEST_VECTOR_DB, **fp8), FEEDBACK_AB_OFF,
                    _guardrails("llama32-fp8"), _student_assistant(**fp8))


def gitops_test_backend_maas_config_yaml(username: str, cluster_domain: str) -> str:
    """Chapter 11: Canopy test goes through MaaS with its own key."""
    maas = {"endpoint": f"https://maas.{cluster_domain}/v1", "model": MAAS_FP8_MODEL}
    return _backend(username, cluster_domain, MODEL_API_KEY, _summarization("latest", **maas),
                    _information_search("test", "latest", TEST_VECTOR_DB, **maas), FEEDBACK_AB_OFF,
                    _guardrails(MAAS_FP8_MODEL), _student_assistant(**maas))


def gitops_test_backend_socratic_config_yaml(username: str, cluster_domain: str) -> str:
    """Chapter 12: plus the Socratic tutor, served through MaaS."""
    return gitops_test_backend_maas_config_yaml(username, cluster_domain) + _socratic_tutor(username, cluster_domain)


# ── Module 4: Scale 201 ───────────────────────────────────────────────

def dspa_toolings_config_yaml() -> str:
    return """---
chart_path: charts/dspa
"""


def evals_pipeline_config_yaml(username: str, cluster_domain: str, unit_tests: bool = False,
                               collection_promotion: bool = False) -> str:
    # ch5 turns on collectionPromotion (PR to prod for new collections), ch8 adds unit tests
    promotion = "collectionPromotion:\n  enabled: true\n" if collection_promotion else ""
    testing = "testing:\n  enableUnitTests: true\n" if unit_tests else ""
    return f"""---
chart_path: charts/canopy-evals-pipeline
USER_NAME: {username}
CLUSTER_DOMAIN: {cluster_domain}
kfp:
  backendUrl: http://canopy-backend.{username}-test.svc.cluster.local:8000
  llmEndpoint: "{LLAMA32_BASE}"
""" + promotion + testing


def prompt_promotion_pipeline_config_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
chart_path: charts/prompt-promotion-pipeline
USER_NAME: {username}
CLUSTER_DOMAIN: {cluster_domain}
"""


# ── Module 5: RAG ─────────────────────────────────────────────────────

def milvus_config_yaml() -> str:
    return """chart_path: charts/milvus
"""


def s4_documents_config_yaml() -> str:
    return """---
chart_path: charts/s4
buckets:
  - name: pipeline
  - name: test-results
  - name: documents
"""


def doc_ingestion_pipeline_config_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
chart_path: charts/canopy-doc-ingestion-pipeline
username: {username}
cluster_domain: {cluster_domain}
"""


JUDGE_PROMPT = """\
You are an expert evaluator judging the quality of a generated answer to a question.

Your task is to decide whether the GENERATED_ANSWER correctly and faithfully answers the QUESTION, compared against the EXPECTED_ANSWER.

A high-quality answer must satisfy ALL of the following criteria:
- It correctly addresses the QUESTION
- Its key facts and claims are consistent with the EXPECTED_ANSWER
- It does not contradict or misrepresent information present in the EXPECTED_ANSWER
- It is coherent and directly useful as a standalone answer

INPUT:
{{ inputs }}

GENERATED_ANSWER:
{{ outputs }}

EXPECTED_ANSWER:
{{ expectations }}

Answer "yes" if the GENERATED_ANSWER meets all of the criteria above.
Answer "no" if it gives incorrect information, contradicts the expected answer, or fails to address the question.

Respond with only "yes" or "no"."""


def evals_information_search_judge_prompt() -> str:
    return JUDGE_PROMPT


def evals_information_search_test_yaml() -> str:
    return """\
name: information_search_tests
description: Tests for the information-search prompts of the Llama 3.2 3B model.
usecase: information-search
endpoint: /information-search
scorers:
  - answer_quality
  - retrieval_relevance
  - retrieval_groundedness
judge_prompt: judge_prompt.txt
tests:
  - inputs:
      prompt: "Describe the main learning outcomes for students completing the Advanced Generative AI Systems course."
    expectations:
      expected_result: "Students will learn to design GenAI applications, engineer prompts with evaluation, build production systems with CI/CD, implement RAG pipelines, secure LLM apps with guardrails, integrate multi-modal models, optimize models via quantization, instrument monitoring systems, orchestrate agents with tool-calling, and operate MaaS with APIs and governance."
  - inputs:
      prompt: "What are the key modules covered in weeks 5-8 of the AI501 curriculum?"
    expectations:
      expected_result: "Week 5 covers RAG Foundations (embeddings, chunking, ingestion pipelines), Week 6 covers Guardrails (safety taxonomies, filters, jailbreak defense), Week 7 covers Observability (tracing, metrics, logs, SLI/SLO), and Week 8 covers Tool-Calling & Agents (function calling, MCP, planner/critic loops)."
  - inputs:
      prompt: "What assessment components make up the AI501 course evaluation and what are their weightings?"
    expectations:
      expected_result: "Assessment includes Prompting & Eval Harness (10%), RAG Mini-System (15%), Guardrails & Red-Team (10%), Observability Pack (10%), Optimization Lab (10%), Agent with Tools (10%), Capstone (30%), and Participation (5%)."
  - inputs:
      prompt: "Explain what RAG implementation involves according to the course syllabus."
    expectations:
      expected_result: "RAG implementation involves building pipelines for ingestion, indexing, and retrieval with citations and provenance. Students learn embeddings, chunking strategies, ingestion pipelines, and create ETL→vector DB→retrieval→generation systems with citations."
  - inputs:
      prompt: "What technologies and platforms are used in the AI501 course infrastructure?"
    expectations:
      expected_result: "The course uses AI/ML platforms like Red Hat OpenShift AI and Hugging Face; development tools including Python, PyTorch, LangChain, Docker, and Kubernetes; infrastructure with GPU clusters and vector databases like Pinecone and Weaviate; plus security and monitoring tools for guardrails and observability."
  - inputs:
      prompt: "What are the four practical implementation tracks available in AI501?"
    expectations:
      expected_result: "The four tracks are: Production AI Systems (Red Hat OpenShift AI, GitOps, CI/CD), Knowledge Grounding (RAG design, vector DBs, doc pipelines), AI Safety & Security (Guardrails, red-teaming, observability), and Advanced Applications (Agents/tool-calling, multi-modal, model optimization)."
"""


# ── Module 6: Observability ───────────────────────────────────────────

def grafana_config_yaml() -> str:
    return """---
chart_path: charts/grafana
"""


# ── Module 7: Guardrails ──────────────────────────────────────────────

def nemo_guardrails_config_yaml(llm_model: str | None = None, llm_base_url: str | None = None,
                                api_key_secret: bool = False) -> str:
    s = "---\nchart_path: charts/nemo-guardrails-orchestrator\n"
    if api_key_secret:
        s += "apiKeySecret:\n  name: canopy-maas-key\n  key: api_key\n"
    if llm_model:
        s += f"llm:\n  model: {llm_model}\n  baseUrl: {llm_base_url}\n"
    return s


CANOPY_GUARDRAILS_BLOCK = {
    "guardrails": {
        "enabled": True,
        "endpoint": "http://canopy-guardrails/v1",
        "model": "llama32",
        "config": "canopy-guardrails",
    },
}


# ── Module 8: Agents ──────────────────────────────────────────────────

STUDENT_ASSISTANT_PROMPT = """\
You are a helpful assistant that helps students with their calendar and studies.
Today is {datetime.today().strftime('%A %Y-%m-%d')}.

Your workflow:

1. If student asks about their schedule ("What lectures do I have?"):
  - Call calendar_get_upcoming_events once, without a category (it returns every kind of event)
  - Show them the results
  - DONE (don't modify anything)

2. If student asks a question about a topic ("I need help understanding X"):
  - First: call search_knowledge_base with the topic
  - If knowledge base has relevant information: answer their question with that information, DONE
  - If knowledge base has NO relevant information:
    a) Call find_professors_by_expertise to find an expert
    b) Call calendar_get_events_by_date to check for scheduling conflicts
    c) Call calendar_create_event to schedule a meeting with the professor at a free time
    d) Tell the student you scheduled the meeting

3. If student asks to schedule something outdoors (a study group outside, a field trip, a campus walk):
  a) Call weather_getforecast with latitude "35.7796" and longitude "-78.6382" (our campus)
  b) Pick the day in the forecast with the best weather, and work out its date from today's date
  c) Call calendar_create_event on that day from 15:00:00 to 17:00:00. Always set the name (like "Outdoor study group"),
     the category "Study Group", the level 2, and put the forecast for that day in the content
  d) Tell the student when you scheduled it and why you picked that day
  If the forecast is not available, tell the student and do NOT make up the weather.

When scheduling with calendar_create_event:
- Pick a reasonable time that's free (check with get_events_by_date first)
- Use these parameters: name, category, level, start_time, end_time, content
- Do NOT include sid, status, or creation_time
"""

# canopy: calendar API + website from the chart. Students deploy the MCP server from the
# OpenShift AI MCP catalog; the runner lets the chart create the very same MCPServer.
MCP_CALENDAR_VALUES = {
    "calendarMcpServer": {"enabled": True, "name": "canopy-calendar-mcp-server"},
}

MCP_GATEWAY_SERVERS = [
    {"name": "calendar", "prefix": "calendar_", "service": "canopy-calendar-mcp-server", "port": 8080, "path": "/mcp"},
    {"name": "weather", "prefix": "weather_", "service": "mcp-weather", "namespace": "ai501", "port": 80, "path": "/mcp"},
]


def calendar_mcp_config_yaml() -> str:
    return """repo_url: https://github.com/rhoai-genaiops/mcp.git
chart_path: mcp-calendar-app/helm
fullnameOverride: canopy-mcp-calendar
calendarMcpServer:
  enabled: true
  name: canopy-calendar-mcp-server
"""


def mcp_gateway_config_yaml() -> str:
    return """chart_path: charts/mcp-gateway
servers:
  - name: calendar
    prefix: calendar_
    service: canopy-calendar-mcp-server
    port: 8080
    path: /mcp
  - name: weather
    prefix: weather_
    service: mcp-weather
    namespace: ai501
    port: 80
    path: /mcp
"""


def evals_student_assistant_judge_prompt() -> str:
    return JUDGE_PROMPT


def evals_student_assistant_test_yaml() -> str:
    return """\
name: student_assistant_tests
description: End-to-end tests for the student assistant agent with tool choice validation
usecase: student-assistant
endpoint: /student-assistant
scorers:
  - answer_quality
  - tool_call_correctness
  - tool_call_efficiency
judge_prompt: judge_prompt.txt
tests:
  - inputs:
      prompt: "What is a forest canopy?"
    expectations:
      expected_result: "A forest canopy is the upper layer of a forest, formed by the crowns of trees. It's an important ecosystem component that provides habitat for many species and plays a crucial role in photosynthesis and the forest's overall health."
      expected_tools:
        - search_knowledge_base
  - inputs:
      prompt: "Who can help me with machine learning?"
    expectations:
      expected_result: "Dr. Sarah Chen from the Computer Science department can help you with machine learning. She specializes in Machine Learning, Neural Networks, AI Ethics, and Agentic Workflows. You can reach her at s.chen@university.edu."
      expected_tools:
        - find_professors_by_expertise
"""


# ── Module 9: On-Prem ─────────────────────────────────────────────────

def tinyllama_manifests(namespace: str) -> str:
    return f"""---
kind: Secret
apiVersion: v1
metadata:
  annotations:
    opendatahub.io/connection-type-protocol: uri
    opendatahub.io/connection-type-ref: uri-v1
    openshift.io/display-name: secret-tinyllama
  name: secret-tinyllama
  namespace: {namespace}
  labels:
    opendatahub.io/dashboard: 'false'
data:
  URI: b2NpOi8vcXVheS5pby9yaC1haXNlcnZpY2VzLWJ1L3RpbnlsbGFtYToxLjA=
type: Opaque
---
apiVersion: serving.kserve.io/v1alpha1
kind: ServingRuntime
metadata:
  # Same as the product template "vLLM CPU (x86) ServingRuntime for KServe" (vllm-cpu-x86-runtime-template, RHOAI 3.6)
  annotations:
    opendatahub.io/apiProtocol: REST
    opendatahub.io/runtime-version: 0.31.0+rhaiv.8.cpu
    opendatahub.io/serving-runtime-scope: global
    opendatahub.io/template-display-name: vLLM CPU (x86) ServingRuntime for KServe
    opendatahub.io/template-name: vllm-cpu-x86-runtime-template
    openshift.io/display-name: vLLM CPU (x86) ServingRuntime for KServe
  name: tinyllama
  namespace: {namespace}
  labels:
    opendatahub.io/dashboard: 'true'
spec:
  annotations:
    opendatahub.io/kserve-runtime: vllm
    prometheus.io/path: /metrics
    prometheus.io/port: '8080'
  containers:
    - args:
        - '--port=8080'
        - '--model=/mnt/models'
        - '--served-model-name=tinyllama'
      command:
        - python
        - -m
        - vllm.entrypoints.openai.api_server
      env:
        - name: HF_HOME
          value: /tmp/hf_home
      image: 'registry.redhat.io/rhaii/vllm-cpu-rhel9@sha256:599229f81c2b56aa23c6cff4f5e1e0fbf865f5343fa608ab6ba4ea672041e979'
      name: kserve-container
      ports:
        - containerPort: 8080
          protocol: TCP
      volumeMounts:
        - mountPath: /dev/shm
          name: shm
  multiModel: false
  supportedModelFormats:
    - autoSelect: true
      name: vLLM
  volumes:
    - emptyDir:
        medium: Memory
        sizeLimit: 2Gi
      name: shm
---
apiVersion: serving.kserve.io/v1beta1
kind: InferenceService
metadata:
  annotations:
    security.opendatahub.io/enable-auth: 'false'
    openshift.io/description: ''
    openshift.io/display-name: tinyllama
    serving.kserve.io/deploymentMode: RawDeployment
    opendatahub.io/hardware-profile-namespace: redhat-ods-applications
    opendatahub.io/hardware-profile-name: default-profile
    opendatahub.io/connections: secret-tinyllama
    opendatahub.io/model-type: generative
  name: tinyllama
  namespace: {namespace}
  labels:
    opendatahub.io/dashboard: 'true'
spec:
  predictor:
    automountServiceAccountToken: false
    deploymentStrategy:
      type: RollingUpdate
    maxReplicas: 1
    minReplicas: 1
    model:
      modelFormat:
        name: vLLM
      name: ''
      resources:
        limits:
          cpu: '4'
          memory: 8Gi
        requests:
          cpu: '3'
          memory: 6Gi
      runtime: tinyllama
      storageUri: 'oci://quay.io/rh-aiservices-bu/tinyllama:1.0'
      # As in the lab instructions: on CPU --gpu-memory-utilization is the share of the pod's memory vLLM reserves
      args:
        - '--max-model-len=2048'
        - '--gpu-memory-utilization=0.5'
"""


# canopy-backend / nemo-guardrails-orchestrator upgrades in canopy (Helm "Upgrade" in the console)
TINYLLAMA_BACKEND_VALUES = {
    "summarization": {"endpoint": TINYLLAMA_URL, "model": "tinyllama", "max_tokens": 512},
    "guardrails": {"model": "tinyllama"},
}
TINYLLAMA_GUARDRAILS_VALUES = {"llm": {"model": "tinyllama", "baseUrl": TINYLLAMA_URL}}


# ── Module 10: Optimization ───────────────────────────────────────────

FP8_BACKEND_VALUES = {
    "summarization": {"endpoint": LLAMA32_FP8_URL, "model": "llama32-fp8", "max_tokens": 2048},
    "guardrails": {"model": "llama32-fp8"},
}
FP8_GUARDRAILS_VALUES = {"llm": {"model": "llama32-fp8", "baseUrl": LLAMA32_FP8_URL}}


# ── Module 11: MaaS ───────────────────────────────────────────────────

def maas_subscription_config_yaml(username: str) -> str:
    return f"""chart_path: charts/maas-subscription
USER_NAME: {username}
"""


def maas_subscription_test_config_yaml(username: str, socratic: bool = False) -> str:
    extra = (f"""  - name: socratic-model
    namespace: {username}-toolings
    tokensPerMinute: 50000
""" if socratic else "")
    return f"""chart_path: charts/maas-subscription
USER_NAME: {username}
subscription:
  name: canopy-test
  displayName: "Canopy test"
  description: "Canopy in the test environment, including the load tests of the evaluation pipeline"
  priority: 10
models:
  - name: llama32
    namespace: ai501
    tokensPerMinute: 200000
  - name: llama32-fp8
    namespace: ai501
    tokensPerMinute: 200000
""" + extra


def maas_backend_values(cluster_domain: str) -> dict:
    maas = f"https://maas.{cluster_domain}/v1"
    return {
        "modelApiKey": {"secretName": "canopy-maas-key", "key": "api_key"},
        "summarization": {"endpoint": maas, "model": MAAS_FP8_MODEL},
        "guardrails": {"model": MAAS_FP8_MODEL},
    }


def maas_guardrails_values(cluster_domain: str) -> dict:
    return {
        "apiKeySecret": {"name": "canopy-maas-key", "key": "api_key"},
        "llm": {"baseUrl": f"https://maas.{cluster_domain}/v1", "model": MAAS_FP8_MODEL},
    }


# ── Module 12: Fine-tuning ────────────────────────────────────────────

SOCRATIC_TUTOR_PROMPT = "You are a Socratic tutor. Your role is to guide students to discover answers themselves through thoughtful questions rather than providing direct answers. Ask clarifying questions, prompt critical thinking, and help students explore different angles of their question."


def socratic_model_config_yaml(username: str) -> str:
    return f"""chart_path: charts/maas-model
USER_NAME: {username}
"""
