# SPDX-License-Identifier: EUPL-1.2
"""Skip native matrices only on narrowly recognized application-only pushes."""
import os
import re
import subprocess

APP = re.compile(
    r"(?:apps/(?:control|shared|web|cluster|mcp)/.+|docs/.+|\.handoff/.+|"
    r"dnf/(?:prepare\.sh|sign\.sh|test\.sh|stratotensor-early\.repo|stratotensor-release-early\.spec)|"
    r"rpm/(?:test_activation\.py|initialize\.py|README\.md|build\.sh|stratotensor-studio(?:-server\.spec|\.service)?|studio\.conf|verify\.py)|"
    r"README\.md|HANDOFF\.md|tests/studio-browser-smoke\.mjs|tests/personalization_panel\.py|"
    r"tests/test_(?:recovery|accounts|workspace|ci_scope|training|rag)\.py|"
    r"tools/(?:personal_library|personal_memory|accounts|training_jobs|tiny_transformer|rag_plugin|render-manuals|render-architecture|architecture-index|knowledge_recovery|workspace_store)\.py|"
    r"tools/publish-pdf\.sh|"
    r"packaging/(?:preview\.cmake|build-preview\.sh)|"
    r"\.github/(?:scripts/(?:attach-dnf|configure-signing)\.sh|ci_scope\.py|workflows/(?:dnf-live|test-dnf|early-dnf|studio-rpm|ci|performance|package-preview|repository-test|documentation)\.yml))"
)


def scope(event, before):
    if event != "push" or not re.fullmatch("[a-f0-9]{40}", before):
        return "full"
    diff = subprocess.run(["git", "diff", "--no-renames", "--name-only", "-z", before, "HEAD", "--"],
                          capture_output=True)
    if diff.returncode or not diff.stdout:
        return "full"
    paths = diff.stdout.rstrip(b"\0").split(b"\0")
    return "studio" if all(APP.fullmatch(os.fsdecode(path)) for path in paths) else "full"


if __name__ == "__main__":
    print("scope=" + scope(os.environ["GITHUB_EVENT_NAME"], os.environ.get("BEFORE", "")))
