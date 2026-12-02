# Container development toolchain

The root Compose service is separate from the Jekyll website preview.
Use Docker Engine, Docker Compose v2, Git, Make and flock (util-linux) on the host.
No host Python, Ruby or project virtual environment is required for the
container targets. This first release is opt-in while the real container
acceptance checks run.

## Build and check

```sh
make TOOLCHAIN=container python-install
make TOOLCHAIN=container test
make TOOLCHAIN=container lint-check
make TOOLCHAIN=container typecheck
make TOOLCHAIN=container build
```

The build target runs lint, typing, spelling, tests and the existing
documentation build. The documentation and changelog targets retain the
existing generated-file staging behavior. The website preview remains
`make TOOLCHAIN=container run-docs`.

The image uses the project's pinned Ruby base image, Debian Python 3.11,
the reviewed Python dependency constraints and the existing Gemfile.lock.
The image uses the locked Gemfile even during temporary README builds.
The build installs dependencies without host credentials. OS security
updates and remote theme content can still vary between builds.

## Git hooks

```sh
make TOOLCHAIN=container pre-commit-init
```

The installer prepares all configured pre-commit environments before
changing either hook. It recognizes the standard pre-commit wrapper,
preserves the old wrappers in a private directory under .git, and refuses
custom, symlinked or legacy hooks and custom core.hooksPath settings.
The installed hooks run the original pre-commit configuration, including
documentation, changelog, spelling and conventional commit-message checks.
A nonzero exit blocks the normal Git operation. Use ordinary host Git
commands to review, commit and push; the build toolchain never pushes.

If the installer refuses a hook, review its actual contents before
migrating it. To return to the native workflow, restore the backed-up hooks
after repairing the native environment, or reinstall standard pre-commit
hooks using that environment. Do not skip checks.

## Runtime boundary

The service runs as the invoking user's UID and GID with a read-only
container filesystem, a temporary home, dropped Linux capabilities and
no Docker socket or SSH-agent mount. The checkout is mounted writable
at its original absolute path so Git temporary index and message paths
remain valid. Build context excludes .git and the rest of the checkout
except the dependency-installation inputs.

A normal checkout with a local .git directory is required; linked
worktrees, external index paths and root execution are refused.
The pre-commit cache is isolated per checkout under .git.
Host virtual environments and preserved virtual environment backups are
excluded from source discovery; existing backups are not deleted.
The wrapper ignores implicit Compose dotenv loading.
Public package and hook downloads require network access.
The existing native targets remain available with TOOLCHAIN=native.

Commands are serialized per checkout using a Git-directory lock. After a
run or hook finishes, the wrapper removes only its exact idle Compose
default network, verified by name, Compose labels and network ID. Active
and unrelated networks are left alone; cleanup errors preserve the command
exit status. A forcibly killed wrapper may leave an idle network behind.

The hosted toolchain acceptance job also generates root-domain and project-path
Agency fixtures, builds a reference with the reviewed fixture Gemfile lock,
and compares the loopback-only Compose preview to the production build. It
checks the non-root user, read-only mounts and filesystem, dropped
capabilities, source-file denial, and scoped container/network cleanup.
Sitemap locations are compared independently of timestamps. CSS source maps
normalize only the random remote-theme extraction directory, not their
mappings or source contents. The test requires a dedicated GitHub-hosted runner
with port 4000 available; it is not a production deployment.
