from typing import Literal

from langgraph.graph import (
    StateGraph,
    START,
    END,
)

from langchain_core.messages import AIMessage

from app.core.schemas import (
    AgentState,
    InputState,
    OutputState,
)

from app.runtime.nodes import AgentNodes
from app.core.exceptions import TaskError


# -----------------------------------------
# Route after task initialization
# -----------------------------------------

def route_after_initialize(
    state: AgentState,
) -> Literal["plan_website", "end"]:

    if state["status"] == "planning":

        return "plan_website"

    return "end"


# -----------------------------------------
# Route after website planning
# -----------------------------------------

def route_after_planning(
    state: AgentState,
) -> Literal["invoke_coding_agent", "end"]:

    if state["status"] == "running":

        return "invoke_coding_agent"

    return "end"


# -----------------------------------------
# Route after coding agent invocation
# -----------------------------------------

def route_after_coding(
    state: AgentState,
) -> Literal[
    "execute_tools",
    "finalize_task",
    "end",
]:

    if state["status"] != "running":

        return "end"

    last_message = state["messages"][-1]

    if (
        isinstance(last_message, AIMessage)
        and last_message.tool_calls
    ):

        return "execute_tools"

    return "finalize_task"


# -----------------------------------------
# Route after tool execution
# -----------------------------------------

def route_after_tools(
    state: AgentState,
) -> Literal["invoke_coding_agent", "end"]:

    if state["status"] == "running":

        return "invoke_coding_agent"

    return "end"


# -----------------------------------------
# Build Agent Graph
# -----------------------------------------

def build_graph(nodes: AgentNodes):

    builder = StateGraph(
        AgentState,
        input_schema=InputState,
        output_schema=OutputState,
    )

    # Register execution nodes.

    builder.add_node(
        "initialize_task",
        nodes.initialize_task,
    )

    builder.add_node(
        "plan_website",
        nodes.plan_website,
    )

    builder.add_node(
        "invoke_coding_agent",
        nodes.invoke_coding_agent,
    )

    builder.add_node(
        "execute_tools",
        nodes.execute_tools,
    )

    builder.add_node(
        "finalize_task",
        nodes.finalize_task,
    )

    # Entry point.

    builder.add_edge(
        START,
        "initialize_task",
    )

    # Route after initialization.

    builder.add_conditional_edges(
        "initialize_task",
        route_after_initialize,
        {
            "plan_website": "plan_website",
            "end": END,
        },
    )

    # Route after planning.

    builder.add_conditional_edges(
        "plan_website",
        route_after_planning,
        {
            "invoke_coding_agent": (
                "invoke_coding_agent"
            ),
            "end": END,
        },
    )

    # Route after coding.

    builder.add_conditional_edges(
        "invoke_coding_agent",
        route_after_coding,
        {
            "execute_tools": "execute_tools",
            "finalize_task": "finalize_task",
            "end": END,
        },
    )

    # Route after tool execution.

    builder.add_conditional_edges(
        "execute_tools",
        route_after_tools,
        {
            "invoke_coding_agent": (
                "invoke_coding_agent"
            ),
            "end": END,
        },
    )

    # Finalization always ends execution.

    builder.add_edge(
        "finalize_task",
        END,
    )

    return builder.compile()

# -----------------------------------------
# Integrated workflow:
# Route after task initialization
# -----------------------------------------

def route_after_integrated_initialize(
    state: AgentState,
) -> Literal[
    "plan_website",
    "modify_website",
    "end",
]:

    if state["status"] == "planning":

        return "plan_website"

    if (
        state["status"] == "running"
        and state.get("task_type") == "modification"
    ):

        return "modify_website"

    return "end"

# -----------------------------------------
# Integrated workflow:
# Route after coding agent invocation
# -----------------------------------------

def route_after_integrated_coding(
    state: AgentState,
) -> Literal[
    "execute_tools",
    "evaluate_website",
    "end",
]:

    if state["status"] != "running":

        return "end"

    messages = state.get(
        "messages",
        [],
    )

    if not messages:

        return "end"

    last_message = messages[-1]

    if not isinstance(
        last_message,
        AIMessage,
    ):

        return "end"

    if last_message.tool_calls:

        return "execute_tools"

    return "evaluate_website"

# -----------------------------------------
# Route after website evaluation
# -----------------------------------------

def route_after_evaluation(
    state: AgentState,
) -> Literal[
    "finalize_validated_task",
    "correct_website",
    "end",
]:

    if state["status"] != "running":

        return "end"

    evaluation = state.get(
        "evaluation_result"
    )

    if evaluation is None:

        return "end"

    if evaluation.passed:

        return "finalize_validated_task"

    if evaluation.requires_correction:

        return "correct_website"

    return "end"

# -----------------------------------------
# Route after correction or modification
# -----------------------------------------

def route_after_repair(
    state: AgentState,
) -> Literal[
    "finalize_validated_task",
    "end",
]:

    if state["status"] != "running":

        return "end"

    return "finalize_validated_task"

# -----------------------------------------
# Build integrated Phase 2 agent graph
# -----------------------------------------

def build_integrated_graph(
    nodes: AgentNodes,
):

    if nodes.usage_manager is None:

        raise TaskError(
            "Integrated workflow requires "
            "a Usage Manager."
        )

    builder = StateGraph(

        AgentState,

        input_schema=InputState,

        output_schema=OutputState,

    )

    # -----------------------------------------
    # Register execution nodes
    # -----------------------------------------

    builder.add_node(
        "initialize_task",
        nodes.initialize_task,
    )

    builder.add_node(
        "plan_website",
        nodes.plan_website,
    )

    builder.add_node(
        "invoke_coding_agent",
        nodes.invoke_coding_agent,
    )

    builder.add_node(
        "execute_tools",
        nodes.execute_tools,
    )

    builder.add_node(
        "evaluate_website",
        nodes.evaluate_website,
    )

    builder.add_node(
        "correct_website",
        nodes.correct_website,
    )

    builder.add_node(
        "modify_website",
        nodes.modify_website,
    )

    builder.add_node(
        "finalize_validated_task",
        nodes.finalize_validated_task,
    )

    builder.add_node(
        "finalize_usage",
        nodes.finalize_usage,
    )

    # -----------------------------------------
    # Entry point
    # -----------------------------------------

    builder.add_edge(
        START,
        "initialize_task",
    )

    # -----------------------------------------
    # Route after initialization
    # -----------------------------------------

    builder.add_conditional_edges(

        "initialize_task",

        route_after_integrated_initialize,

        {
            "plan_website": "plan_website",

            "modify_website": "modify_website",

            "end": "finalize_usage",
        },

    )

    # -----------------------------------------
    # Route after website planning
    # -----------------------------------------

    builder.add_conditional_edges(

        "plan_website",

        route_after_planning,

        {
            "invoke_coding_agent": (
                "invoke_coding_agent"
            ),

            "end": "finalize_usage",
        },

    )

    # -----------------------------------------
    # Route after coding agent invocation
    # -----------------------------------------

    builder.add_conditional_edges(

        "invoke_coding_agent",

        route_after_integrated_coding,

        {
            "execute_tools": "execute_tools",

            "evaluate_website": "evaluate_website",

            "end": "finalize_usage",
        },

    )

    # -----------------------------------------
    # Route after tool execution
    # -----------------------------------------

    builder.add_conditional_edges(

        "execute_tools",

        route_after_tools,

        {
            "invoke_coding_agent": (
                "invoke_coding_agent"
            ),

            "end": "finalize_usage",
        },

    )

    # -----------------------------------------
    # Route after website evaluation
    # -----------------------------------------

    builder.add_conditional_edges(

        "evaluate_website",

        route_after_evaluation,

        {
            "finalize_validated_task": (
                "finalize_validated_task"
            ),

            "correct_website": "correct_website",

            "end": "finalize_usage",
        },

    )

    # -----------------------------------------
    # Route after automatic correction
    # -----------------------------------------

    builder.add_conditional_edges(

        "correct_website",

        route_after_repair,

        {
            "finalize_validated_task": (
                "finalize_validated_task"
            ),

            "end": "finalize_usage",
        },

    )

    # -----------------------------------------
    # Route after website modification
    # -----------------------------------------

    builder.add_conditional_edges(

        "modify_website",

        route_after_repair,

        {
            "finalize_validated_task": (
                "finalize_validated_task"
            ),

            "end": "finalize_usage",
        },

    )

    # -----------------------------------------
    # Finalize successful website tasks
    # -----------------------------------------

    builder.add_edge(

        "finalize_validated_task",

        "finalize_usage",

    )

    # -----------------------------------------
    # End workflow after usage finalization
    # -----------------------------------------

    builder.add_edge(

        "finalize_usage",

        END,

    )

    return builder.compile()