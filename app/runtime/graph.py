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