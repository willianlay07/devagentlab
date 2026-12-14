import os
from pathlib import Path

from dotenv import load_dotenv


def main():

    load_dotenv()

    app_name = os.getenv("APP_NAME", "DevAgent Lab")
    app_version = os.getenv("APP_VERSION", "1.0.0")
    model_name = os.getenv("OPENAI_MODEL")

    api_key = os.getenv("OPENAI_API_KEY")

    workspace_root = Path(
        os.getenv("WORKSPACE_ROOT", "./workspaces")
    ).resolve()

    workspace_root.mkdir(
        parents=True,
        exist_ok=True
    )

    print("=" * 50)
    print(f"{app_name} v{app_version}")
    print("Autonomous AI Website Coding Agent")
    print("=" * 50)

    print(f"Model: {model_name}")
    print(f"Workspace: {workspace_root}")

    if not api_key or api_key == "your_openai_api_key":
        print("Error: OpenAI API key is not configured.")
        return

    print("Environment configuration: OK")
    print("Project setup completed successfully.")


if __name__ == "__main__":
    main()