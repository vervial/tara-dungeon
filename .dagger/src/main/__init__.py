"""Run the repository's mise tasks in a shared container environment."""

import asyncio
import tomllib
from typing import Annotated

import dagger
from dagger import DefaultPath, Ignore, dag, function, object_type


Source = Annotated[
    dagger.Directory,
    DefaultPath("/"),
    Ignore(
        [
            ".git",
            ".venv",
            "**/.venv",
            "**/__pycache__",
            "**/*.pyc",
            ".ruff_cache",
            ".env",
            ".env.*",
            "**/.env",
            "**/.env.*",
            "infra/firecracker/.cache",
            "mutants",
            "results/runs",
            "dungeon_crawler/runs",
            ".dagger/.venv",
            ".dagger/sdk",
        ]
    ),
]

# Debian/glibc supports the Python builds installed by mise. The mise image is Alpine.
PYTHON_IMAGE = (
    "python:3.13.18-slim@sha256:48d884813cf44e927cf64c5529dd630dd3b18338c6dc727991eef9b71e934a20"
)
MISE_URL = "https://github.com/jdx/mise/releases/download/v2026.11.8/mise-v2026.11.8-linux-x64"
MISE_SHA256 = "32b6abe844efa43d37d7ac4ed21d2ec41e9479d66feb19b0db8d2c548cd6e36d"


@object_type
class TaraCi:
    async def _environment(self, source: dagger.Directory) -> dagger.Container:
        tools = tomllib.loads(await source.file("mise.toml").contents())["tools"]
        container = (
            dag.container()
            .from_(PYTHON_IMAGE)
            .with_entrypoint([])
            .with_file("/usr/local/bin/mise", dag.http(MISE_URL), permissions=0o755)
            .with_new_file("/tmp/mise.sha256", f"{MISE_SHA256}  /usr/local/bin/mise\n")
            .with_exec(["sha256sum", "--check", "/tmp/mise.sha256"])
            .with_workdir("/src")
            .with_env_variable("MISE_TRUSTED_CONFIG_PATHS", "/src/mise.toml")
            .with_env_variable("UV_CACHE_DIR", "/root/.cache/uv")
            .with_mounted_cache("/root/.cache/uv", dag.cache_volume("tara-uv"))
            .with_exec(["mise", "install", f"python@{tools['python']}", f"uv@{tools['uv']}"])
        )
        for name in ("mise.toml", "pyproject.toml", "uv.lock", ".python-version"):
            container = container.with_file(f"/src/{name}", source.file(name))
        return (
            container.with_exec(["mise", "run", "ci:setup"])
            .with_directory("/src/tara_dungeon", source.directory("tara_dungeon"))
            .with_directory("/src/tests", source.directory("tests"))
            .with_directory("/src/scripts", source.directory("scripts"))
            .with_directory("/src/infra", source.directory("infra"))
            .with_directory("/src/.dagger", source.directory(".dagger"))
        )

    @function
    async def quality(self, source: Source) -> str:
        """Check lock, lint, formatting, types, and real server/client tests."""
        return await (await self._environment(source)).with_exec(["mise", "run", "check"]).stdout()

    @function
    async def smoke(self, source: Source) -> str:
        """Run 60 gentle seeds; outcomes are diagnostics, not model results."""
        return await (
            (await self._environment(source))
            .with_exec(["mise", "run", "smoke", "--", "--count", "60", "--difficulty", "gentle"])
            .stdout()
        )

    @function
    async def all(self, source: Source) -> str:
        """Run quality and gentle smoke concurrently; propagate either failure."""
        quality, smoke = await asyncio.gather(self.quality(source), self.smoke(source))
        return f"Quality checks:\n{quality}\nGentle smoke:\n{smoke}"
