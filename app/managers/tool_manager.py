from typing import Any

from langchain_core.tools import (
    BaseTool,
    StructuredTool,
)

from app.core.exceptions import (
    DevAgentError,
    ToolExecutionError,
)

from app.managers.workspace_manager import (
    WorkspaceManager,
)

from app.tools.file_tools import FileTools


class ToolManager:

    def __init__(
        self,
        workspace_manager: WorkspaceManager,
        project_id: str,
    ):

        self.file_tools = FileTools(
            workspace_manager=workspace_manager,
            project_id=project_id,
        )

        self._tools: dict[str, BaseTool] = {}

        self._register_default_tools()

    def _register_default_tools(self) -> None:

        self.register_tool(
            StructuredTool.from_function(
                func=self.file_tools.create_file,
                name="create_file",
                description=(
                    "Create a new website source file "
                    "inside the assigned project workspace. "
                    "Provide a relative file path and "
                    "the complete file content. "
                    "Use update_file if the file "
                    "already exists."
                ),
            )
        )

        self.register_tool(
            StructuredTool.from_function(
                func=self.file_tools.read_file,
                name="read_file",
                description=(
                    "Read the complete UTF-8 text content "
                    "of an existing project file. "
                    "Provide a relative file path. "
                    "Use this before modifying "
                    "an existing file."
                ),
            )
        )

        self.register_tool(
            StructuredTool.from_function(
                func=self.file_tools.update_file,
                name="update_file",
                description=(
                    "Replace the complete content "
                    "of an existing project file. "
                    "Provide a relative file path "
                    "and the complete updated content. "
                    "Preserve unrelated functionality."
                ),
            )
        )

        self.register_tool(
            StructuredTool.from_function(
                func=self.file_tools.list_files,
                name="list_files",
                description=(
                    "List all existing files in the "
                    "assigned project workspace. "
                    "Returns relative file paths."
                ),
            )
        )

    def register_tool(
        self,
        tool: BaseTool,
    ) -> None:

        if tool.name in self._tools:

            raise ToolExecutionError(
                f"Tool already registered: "
                f"{tool.name}"
            )

        self._tools[tool.name] = tool

    def get_tool(
        self,
        name: str,
    ) -> BaseTool:

        if name not in self._tools:

            raise ToolExecutionError(
                f"Unknown tool: {name}"
            )

        return self._tools[name]

    def get_tools(self) -> list[BaseTool]:

        return list(self._tools.values())

    def get_tool_names(self) -> list[str]:

        return list(self._tools.keys())

    def execute_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:

        try:

            tool = self.get_tool(name)

            result = tool.invoke(arguments)

            return {
                "tool_name": name,
                "success": True,
                "result": result,
                "error": "",
            }

        except DevAgentError as error:

            return {
                "tool_name": name,
                "success": False,
                "result": None,
                "error": str(error),
            }

        except Exception:

            # Do not expose internal exception details
            # or server paths to the LLM or user.

            return {
                "tool_name": name,
                "success": False,
                "result": None,
                "error": (
                    "Tool execution failed. "
                    "Check the supplied arguments."
                ),
            }