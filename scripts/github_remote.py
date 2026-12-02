"""Check/create the requested private remote using existing credentials; never print tokens."""

import argparse
import json
import os
import subprocess

from dse.checkpoint import atomic_json
from dse.environment import ROOT

NAME = "Spectral-Simplicial-Decomposition"
OWNER = "LimaGV"


def command(args, environment):
    return subprocess.run(args, cwd=ROOT, env=environment, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true")
    parser.add_argument("--push", action="store_true")
    args = parser.parse_args()
    environment = dict(os.environ, GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never")
    profile = command(["gh", "api", "user"], environment)
    credential_source = "gh"
    if profile.returncode:
        # Standard credential-helper protocol; captured output is never written or printed.
        helper = subprocess.run(["git", "-C", str(ROOT), "credential", "fill"],
                                input=f"protocol=https\nhost=github.com\npath={OWNER}/{NAME}.git\n\n",
                                env=environment, capture_output=True, text=True, check=False,
                                timeout=30)
        fields = dict(line.split("=", 1) for line in helper.stdout.splitlines() if "=" in line)
        if helper.returncode == 0 and fields.get("password"):
            environment["GH_TOKEN"] = fields["password"]
            credential_source = "existing_git_credential_helper"
            profile = command(["gh", "api", "user"], environment)
    status = {"requested_name": NAME, "requested_visibility": "private", "created": False,
              "push": "not_attempted", "credential_source": credential_source}
    if profile.returncode:
        status.update(authenticated=False, remote=None,
                      reason="CLI and existing Git credential helper could not authenticate. The connected GitHub tool can read repositories but has no repository-creation operation.")
    else:
        login = json.loads(profile.stdout)["login"]
        if login != OWNER:
            raise RuntimeError("Authenticated account differs from verified connected owner")
        status.update(authenticated=True, owner=login)
        repo = command(["gh", "api", f"repos/{OWNER}/{NAME}"], environment)
        if repo.returncode and "404" in repo.stderr and args.create:
            created = command(["gh", "repo", "create", f"{OWNER}/{NAME}", "--private",
                               "--description", "Reproducible spectral simplicial decomposition research infrastructure"], environment)
            if created.returncode:
                status.update(reason="Remote creation rejected by existing credential permissions", remote=None)
            else:
                status["created"] = True
                repo = command(["gh", "api", f"repos/{OWNER}/{NAME}"], environment)
        if repo.returncode == 0:
            metadata = json.loads(repo.stdout)
            if not metadata["private"]:
                raise RuntimeError("Existing same-name repository is public; no code will be sent")
            status.update(remote=metadata["html_url"], private=True)
            current = command(["git", "-C", str(ROOT), "remote", "get-url", "origin"], environment)
            clone = metadata["clone_url"]
            if current.returncode:
                added = command(["git", "-C", str(ROOT), "remote", "add", "origin", clone], environment)
                if added.returncode:
                    raise RuntimeError("Could not attach the verified private remote")
            elif current.stdout.strip() != clone:
                raise RuntimeError("Unexpected origin; refusing to alter it")
            if args.push:
                pushed = command(["git", "-C", str(ROOT), "-c", "credential.helper=",
                                  "-c", "credential.helper=!gh auth git-credential",
                                  "push", "-u", "origin", "main"], environment)
                status["push"] = "succeeded" if pushed.returncode == 0 else "failed_without_force"
        elif not status.get("reason"):
            status.update(remote=None, reason="Remote lookup unavailable or repository does not exist; no remote attached")
    atomic_json(ROOT / "reports/local/github_status.json", status)
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
