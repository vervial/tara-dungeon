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
            "**/__pycache__",
            "**/*.pyc",
            ".ruff_cache",
            ".env",
            ".env.*",
            "results/runs",
            "dungeon_crawler/runs",
            ".dagger/.venv",
            ".dagger/sdk",
        ]
    ),
]

# Official mise 2026.11.8 image, linux/amd64. Pin the digest as well as the tool version.
MISE_IMAGE = "ghcr.io/jdx/mise:2026.11.8@sha256:898c2aad4ce48c58683af42f001a52812cea5c3952d3106a3632a2c297eecd27"


@object_type
class TaraCi:
    async def _environment(self, source: dagger.Directory) -> dagger.Container:
        tools = tomllib.loads(await source.file("mise.toml").contents())["tools"]
        container = (
            dag.container()
            .from_(MISE_IMAGE)
            .with_entrypoint([])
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
