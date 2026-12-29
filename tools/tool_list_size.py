"""How much of every conversation the list of tools takes.

Run with ``python -m tools.tool_list_size``. It prints names and sizes only.
The number of tokens is an estimate (four characters each), as in
docs/modernization/PERFORMANCE_REPORT.md. Tools of connected apps are not
counted, because only a running JARVIS knows them. The last line is what the
short list of core/tool_search would take instead.
"""

from __future__ import annotations

import argparse
import sys


def declarations(everywhere: bool = False) -> tuple[list[dict], ...]:
    """Built in, actions and switched-on plugins, as JarvisLive offers them on this
    system, or with those that only another one can use."""
    import main
    from core import system
    from memory.config_manager import get_plugins_subsystem_enabled

    def quiet(_line: str) -> None:
        pass

    root = main.PATHS.resource_root
    names = {tool["name"] for tool in main.TOOL_DECLARATIONS}
    actions = main.discover_actions(root / "actions", names, quiet)
    plugins = []
    if get_plugins_subsystem_enabled():
        plugins = main.safe_discover_plugins(
            plugins_dir=root / "plugins",
            user_plugins_dir=main.PATHS.plugins_dir,
            core_tool_names=names | actions.names(),
            logger=quiet,
        ).get_tool_declarations()
    offered = list if everywhere else system.current().offered
    return tuple(
        main.strip_meta(offered(group))
        for group in (main.TOOL_DECLARATIONS, actions.get_tool_declarations(), plugins)
    )


def report(groups: dict[str, list[dict]], top: int = 15) -> str:
    from providers.schema import payload_size

    sizes = {
        kind: [(payload_size([tool]), tool["name"]) for tool in tools]
        for kind, tools in groups.items()
    }
    every = sorted((size for group in sizes.values() for size in group), reverse=True)
    total = sum(size for size, _ in every)
    lines = [f"{len(every)} tools, {total:,} characters, about {total // 4:,} tokens"]
    for kind, group in sizes.items():
        part = sum(size for size, _ in group)
        lines.append(f"  {kind:<9} {len(group):>3} tools  {part // 4:>7,} tokens")
    lines.append("Largest:")
    lines += [f"  {size // 4:>6,} tokens  {name}" for size, name in every[:top]]
    return "\n".join(lines)


def main_() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=int, default=15)
    top = parser.parse_args().top
    built_in, actions, plugins = declarations()
    print(
        report({"built in": built_in, "actions": actions, "plugins": plugins}, top)
    )
    from core.tool_search import ToolSearch
    from providers.schema import payload_size

    short = ToolSearch(built_in + actions + plugins).declared
    print(
        f"With the short list: {len(short)} tools, "
        f"about {payload_size(short) // 4:,} tokens"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main_())
