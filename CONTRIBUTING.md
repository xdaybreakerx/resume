# Contributing

## Optional local secret scan

The repository includes a Gitleaks hook for staged changes. Install Gitleaks first, then opt in for this clone:

```sh
git config core.hooksPath .githooks
```

To stop using the hook in this clone, run `git config --unset core.hooksPath`. The hook scans staged changes and redacts detected values in its output. CI also scans pull requests and pushes to `main`.

## Dependency update policy

Dependabot groups weekly compatible patch and minor updates for the website manifest and GitHub Actions. TypeScript 7 remains deferred because the current lint tooling supports TypeScript 6 only. Remove the TypeScript 7 ignore after the parser and lint toolchain support it and the project has completed a compatibility check.
