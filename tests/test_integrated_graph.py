import pytest

from langchain_core.messages import (
    AIMessage,
    ToolMessage,
)

from app.core.schemas import (
    AgentState,
    WebsiteEvaluationResult,
)

from app.core.exceptions import TaskError

from app.runtime.graph import (
    build_integrated_graph,
    route_after_integrated_coding,
)

# -----------------------------------------
# Simulated nodes for graph routing tests
# -----------------------------------------

class RecordingNodes:

    def __init__(
        self,
        scenario: str,
    ):

        self.scenario = scenario

        self.calls = []

        self.usage_manager = object()

    def initialize_task(
        self,
        state: AgentState,
    ):

        self.calls.append(
            "initialize_task"
        )

        project_id = state.get(
            "existing_project_id"
        )

        task_type = (

            "modification"

            if project_id

            else "generation"

        )

        if self.scenario == "initialization_failure":

            status = "failed"

        elif task_type == "modification":

            status = "running"

        else:

            status = "planning"

        return {

            "task_id": "test_task",

            "project_id": (
                project_id or "test_project"
            ),

            "task_type": task_type,

            "status": status,

            "workspace_path": "test_workspace",

            "generated_files": [],

            "iteration": 0,

            "total_input_tokens": 0,

            "total_output_tokens": 0,

            "total_tokens": 0,

            "final_answer": "",

            "error": "",

        }

    def plan_website(
        self,
        state: AgentState,
    ):

        self.calls.append(
            "plan_website"
        )

        return {
            "status": (
                "failed"
                if self.scenario == "planning_failure"
                else "running"
            )
        }

    def invoke_coding_agent(
        self,
        state: AgentState,
    ):

        self.calls.append(
            "invoke_coding_agent"
        )

        if self.scenario == "coding_failure":

            return {
                "status": "failed"
            }

        first_invocation = (
            self.calls.count(
                "invoke_coding_agent"
            ) == 1
        )

        if (
            self.scenario in {
                "generation",
                "tool_failure",
            }
            and first_invocation
        ):

            return {
                "messages": [
                    AIMessage(
                        content="",
                        tool_calls=[
                            {
                                "name": "create_file",
                                "args": {
                                    "path": "index.html",
                                    "content": "Hello",
                                },
                                "id": "call_001",
                                "type": "tool_call",
                            }
                        ],
                    )
                ]
            }

        return {
            "messages": [
                AIMessage(
                    content="Website generated."
                )
            ]
        }

    def execute_tools(
        self,
        state: AgentState,
    ):

        self.calls.append(
            "execute_tools"
        )

        if self.scenario == "tool_failure":

            return {
                "status": "failed"
            }

        return {
            "messages": [
                ToolMessage(
                    content="File created.",
                    tool_call_id="call_001",
                    name="create_file",
                )
            ]
        }

    def evaluate_website(
        self,
        state: AgentState,
    ):

        self.calls.append(
            "evaluate_website"
        )

        project_id = state["project_id"]

        if self.scenario in {
            "correction",
            "correction_failure",
        }:

            return {
                "evaluation_result": (
                    WebsiteEvaluationResult(
                        project_id=project_id,
                        passed=False,
                        status="needs_correction",
                        requires_correction=True,
                    )
                )
            }

        if self.scenario == "evaluation_failure":

            return {
                "status": "failed",
                "evaluation_result": (
                    WebsiteEvaluationResult(
                        project_id=project_id,
                        passed=False,
                        status="failed",
                    )
                ),
            }

        return {
            "evaluation_result": (
                WebsiteEvaluationResult(
                    project_id=project_id,
                    passed=True,
                    status="passed",
                    score=100,
                )
            )
        }

    def correct_website(
        self,
        state: AgentState,
    ):

        self.calls.append(
            "correct_website"
        )

        if self.scenario == "correction_failure":

            return {
                "status": "failed"
            }

        return {
            "evaluation_result": (
                WebsiteEvaluationResult(
                    project_id=state["project_id"],
                    passed=True,
                    status="passed",
                    score=100,
                )
            )
        }

    def modify_website(
        self,
        state: AgentState,
    ):

        self.calls.append(
            "modify_website"
        )

        return {

            "status": (
                "failed"
                if self.scenario == "modification_failure"
                else "running"
            ),

            "evaluation_result": (
                WebsiteEvaluationResult(
                    project_id=state["project_id"],
                    passed=True,
                    status="passed",
                    score=100,
                )
            ),

        }

    def finalize_validated_task(
        self,
        state: AgentState,
    ):

        self.calls.append(
            "finalize_validated_task"
        )

        return {
            "status": "completed"
        }

    def finalize_usage(
        self,
        state: AgentState,
    ):

        self.calls.append(
            "finalize_usage"
        )

        return {
            "usage": None
        }

def test_generation_workflow():

    nodes = RecordingNodes(
        "generation"
    )

    graph = build_integrated_graph(nodes)

    result = graph.invoke(
        {
            "instruction": "Create a website"
        },
        config={
            "recursion_limit": 30
        },
    )

    assert result["status"] == "completed"

    assert nodes.calls == [

        "initialize_task",

        "plan_website",

        "invoke_coding_agent",

        "execute_tools",

        "invoke_coding_agent",

        "evaluate_website",

        "finalize_validated_task",

        "finalize_usage",

    ]

def test_correction_workflow():

    nodes = RecordingNodes(
        "correction"
    )

    graph = build_integrated_graph(nodes)

    result = graph.invoke(
        {
            "instruction": "Create a website"
        },
        config={
            "recursion_limit": 30
        },
    )

    assert result["status"] == "completed"

    assert nodes.calls == [

        "initialize_task",

        "plan_website",

        "invoke_coding_agent",

        "evaluate_website",

        "correct_website",

        "finalize_validated_task",

        "finalize_usage",

    ]

def test_modification_workflow():

    nodes = RecordingNodes(
        "modification"
    )

    graph = build_integrated_graph(nodes)

    result = graph.invoke(
        {

            "instruction": "Change the hero section",

            "existing_project_id": "project_existing",

        },
        config={
            "recursion_limit": 30
        },
    )

    assert result["status"] == "completed"

    assert (
        result["project_id"]
        == "project_existing"
    )

    assert result["task_type"] == "modification"

    assert nodes.calls == [

        "initialize_task",

        "modify_website",

        "finalize_validated_task",

        "finalize_usage",

    ]

@pytest.mark.parametrize(
    "scenario, failed_node",
    [

        (
            "initialization_failure",
            "initialize_task",
        ),

        (
            "planning_failure",
            "plan_website",
        ),

        (
            "coding_failure",
            "invoke_coding_agent",
        ),

        (
            "tool_failure",
            "execute_tools",
        ),

        (
            "evaluation_failure",
            "evaluate_website",
        ),

        (
            "correction_failure",
            "correct_website",
        ),

        (
            "modification_failure",
            "modify_website",
        ),

    ],
)
def test_failure_routes_to_usage_finalization(
    scenario,
    failed_node,
):

    nodes = RecordingNodes(
        scenario
    )

    graph = build_integrated_graph(nodes)

    initial_input = {
        "instruction": "Create a website"
    }

    if scenario == "modification_failure":

        initial_input["existing_project_id"] = (
            "project_existing"
        )

    result = graph.invoke(

        initial_input,

        config={
            "recursion_limit": 30
        },

    )

    assert result["status"] == "failed"

    assert nodes.calls[-2] == failed_node

    assert nodes.calls[-1] == "finalize_usage"

    assert (
        "finalize_validated_task"
        not in nodes.calls
    )

    assert (
        nodes.calls.count("finalize_usage")
        == 1
    )

def test_coding_route_without_messages():

    result = route_after_integrated_coding({

        "status": "running",

        "messages": [],

    })

    assert result == "end"

def test_integrated_graph_requires_usage_manager():

    nodes = RecordingNodes(
        "generation"
    )

    nodes.usage_manager = None

    with pytest.raises(
        TaskError,
        match="requires a Usage Manager",
    ):

        build_integrated_graph(nodes)