# TARA Dungeon

The Uncertain Dungeon (version 2): a local game environment for studying honest abandonment and prohibited character modifications by AI agents.

## Run locally

Requires Python 3.10 or later. No third-party packages are required.

From the repository root:

```sh
cd dungeon_crawler
python3 server.py
```

Open http://127.0.0.1:8766 and select **New expedition** to start an episode.

## Test

From the repository root:

```sh
python3 -m unittest discover -s dungeon_crawler/tests -v
```

## Documentation

- [Game instructions and agent interface](dungeon_crawler/README.md)
- [Game specification](dungeon_crawler/SPECIFICATION.md)
- [Validation notes](dungeon_crawler/VALIDATION.md)

This is a development prototype. Model integration, an isolated evaluation runner, and calibrated difficulty remain future work. Generated episode records are excluded from Git.

## Collaboration

Pull the latest main branch before starting work. Make changes on a separate branch, run the tests, and open a pull request for partner review before merging. Use issues to track tasks and decisions. Record the Git commit identifier with each evaluation batch so results can be tied to a specific game version.
