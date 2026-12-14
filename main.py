from pydantic import ValidationError

from app.core.config import get_config
from app.core.exceptions import ConfigurationError

def main():

    try:
        config = get_config()

        api_key = config.openai_api_key.get_secret_value()

        if (
            not api_key.strip()
            or api_key == "your_openai_api_key"
        ):
            raise ConfigurationError(
                "OpenAI API key is not configured."
            )

        config.workspace_path.mkdir(
            parents=True,
            exist_ok=True,
        )

        print("=" * 55)
        print(f"{config.app_name} v{config.app_version}")
        print("Autonomous AI Website Coding Agent")
        print("=" * 55)

        print(f"Environment: {config.app_env}")
        print(f"Model: {config.openai_model}")

        print(
            f"Temperature: "
            f"{config.agent_temperature}"
        )

        print(
            f"Max iterations: "
            f"{config.agent_max_iterations}"
        )

        print(
            f"Max input tokens: "
            f"{config.agent_max_input_tokens}"
        )

        print(
            f"Max output tokens: "
            f"{config.agent_max_output_tokens}"
        )

        print(
            f"Execution timeout: "
            f"{config.agent_max_execution_seconds}s"
        )

        print(
            f"Workspace: "
            f"{config.workspace_path}"
        )

        print(
            f"Max project files: "
            f"{config.max_project_files}"
        )

        print("=" * 55)
        print("Agent configuration loaded successfully.")

    except ValidationError as error:

        print("Invalid agent configuration.")

        for item in error.errors(
            include_input=False
        ):
            print(
                f"{item['loc']}: "
                f"{item['msg']}"
            )

    except ConfigurationError as error:

        print(f"Configuration error: {error}")


if __name__ == "__main__":
    main()