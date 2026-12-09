# Releasing

Every push to `main` that changes the plugin bumps `version` in `wireframe/.claude-plugin/plugin.json` (semver: patch for a fix, minor for a feature, major for a break). The marketplace entry carries no version, so `plugin.json` is the only place it lives. Installed copies update only when the version changes.

Before the push:

```bash
python3 -m unittest discover wireframe/tests   # also with python3.12
claude plugin validate --strict .
claude plugin validate --strict wireframe
```

Then tag the release (this creates `wireframe--v<version>` locally after checking that `plugin.json` and the marketplace entry agree; it does not push):

```bash
claude plugin tag wireframe
```

Tags are pushed by the maintainer, not by an agent.
