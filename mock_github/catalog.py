"""Stub tool definitions that make the mock server's tool list as big as the real one.

They have realistic names, descriptions and parameters (the spec size is the point of
the baseline), but they only echo a canned "ok" response. Tools that the demo prompts
really need (issues, pull requests, CI runs) are implemented in server.py instead.
"""

from __future__ import annotations

# (name, type, required, description)
Param = tuple[str, str, bool, str]

OWNER: Param = ("owner", "str", True, "Repository owner (user or organisation login)")
REPO: Param = ("repo", "str", True, "Repository name")
PAGE: Param = ("page", "int", False, "Page number for pagination (min 1)")
PER_PAGE: Param = ("perPage", "int", False, "Results per page for pagination (min 1, max 100)")
PR_NUMBER: Param = ("pullNumber", "int", True, "Pull request number")
BRANCH: Param = ("branch", "str", False, "Branch name")
RUN_ID: Param = ("run_id", "int", True, "The unique identifier of the workflow run")
QUERY: Param = ("query", "str", True, "Search query using GitHub search syntax")
SORT: Param = ("sort", "str", False, "Sort field (depends on the endpoint)")
ORDER: Param = ("order", "str", False, "Sort order: 'asc' or 'desc'")

R = [OWNER, REPO]

STUBS: list[tuple[str, str, list[Param]]] = [
    # --- Pull requests -------------------------------------------------------
    (
        "create_pull_request",
        "Create a new pull request in a GitHub repository.",
        R
        + [
            ("title", "str", True, "PR title"),
            ("head", "str", True, "Branch containing changes"),
            ("base", "str", True, "Branch to merge into"),
            ("body", "str", False, "PR description"),
            ("draft", "bool", False, "Create as draft PR"),
            ("maintainer_can_modify", "bool", False, "Allow maintainer edits"),
        ],
    ),
    (
        "update_pull_request",
        "Update an existing pull request: title, body, state, base branch or reviewers.",
        R
        + [
            PR_NUMBER,
            ("title", "str", False, "New title"),
            ("body", "str", False, "New description"),
            ("state", "str", False, "New state: 'open' or 'closed'"),
            ("base", "str", False, "New base branch name"),
            ("draft", "bool", False, "Mark pull request as draft (true) or ready for review (false)"),
            ("reviewers", "list", False, "GitHub usernames to request reviews from"),
        ],
    ),
    (
        "merge_pull_request",
        "Merge a pull request in a GitHub repository.",
        R
        + [
            PR_NUMBER,
            ("commit_title", "str", False, "Title for merge commit"),
            ("commit_message", "str", False, "Extra detail for merge commit"),
            ("merge_method", "str", False, "Merge method: 'merge', 'squash' or 'rebase'"),
        ],
    ),
    ("get_pull_request_files", "Get the files changed in a specific pull request.", R + [PR_NUMBER, PAGE, PER_PAGE]),
    ("get_pull_request_diff", "Get the diff of a pull request.", R + [PR_NUMBER]),
    ("get_pull_request_status", "Get the combined status of all status checks for a pull request.", R + [PR_NUMBER]),
    ("get_pull_request_comments", "Get comments for a specific pull request.", R + [PR_NUMBER]),
    ("get_pull_request_reviews", "Get reviews for a specific pull request.", R + [PR_NUMBER]),
    (
        "update_pull_request_branch",
        "Update the branch of a pull request with the latest changes from the base branch.",
        R + [PR_NUMBER, ("expectedHeadSha", "str", False, "The expected SHA of the pull request's HEAD ref")],
    ),
    (
        "create_pending_pull_request_review",
        (
            "Create a pending review for a pull request. Call this first before "
            "adding comments to a pending review, and then submit it."
        ),
        R + [PR_NUMBER, ("commitID", "str", False, "SHA of commit to review")],
    ),
    (
        "add_comment_to_pending_review",
        "Add a review comment to the requester's latest pending pull request review.",
        R
        + [
            PR_NUMBER,
            ("path", "str", True, "The relative path to the file that necessitates a comment"),
            ("body", "str", True, "The text of the review comment"),
            ("subjectType", "str", True, "The level at which the comment is targeted: 'FILE' or 'LINE'"),
            ("line", "int", False, "The line of the blob in the pull request diff that the comment applies to"),
            ("side", "str", False, "The side of the diff to comment on: 'LEFT' or 'RIGHT'"),
            ("startLine", "int", False, "For multi-line comments, the first line of the range"),
            ("startSide", "str", False, "For multi-line comments, the starting side of the diff"),
        ],
    ),
    (
        "submit_pending_pull_request_review",
        "Submit the requester's latest pending pull request review.",
        R
        + [
            PR_NUMBER,
            ("event", "str", True, "The event to perform: 'APPROVE', 'REQUEST_CHANGES' or 'COMMENT'"),
            ("body", "str", False, "The text of the review comment"),
        ],
    ),
    (
        "delete_pending_pull_request_review",
        "Delete the requester's latest pending pull request review.",
        R + [PR_NUMBER],
    ),
    (
        "create_and_submit_pull_request_review",
        "Create and submit a review for a pull request without review comments.",
        R
        + [
            PR_NUMBER,
            ("body", "str", True, "Review comment text"),
            ("event", "str", True, "Review action to perform: 'APPROVE', 'REQUEST_CHANGES' or 'COMMENT'"),
            ("commitID", "str", False, "SHA of commit to review"),
        ],
    ),
    ("request_copilot_review", "Request a GitHub Copilot code review for a pull request.", R + [PR_NUMBER]),
    # --- Actions -------------------------------------------------------------
    (
        "get_workflow",
        "Get details of a workflow by ID or file name.",
        R + [("workflow_id", "str", True, "The workflow ID or workflow file name")],
    ),
    (
        "run_workflow",
        "Run an Actions workflow by workflow ID or file name.",
        R
        + [
            ("workflow_id", "str", True, "The workflow ID (numeric) or workflow file name (e.g. main.yml)"),
            ("ref", "str", True, "The git reference for the workflow. The reference can be a branch or tag name."),
            ("inputs", "dict", False, "Inputs the workflow accepts"),
        ],
    ),
    ("rerun_workflow_run", "Re-run an entire workflow run.", R + [RUN_ID]),
    ("rerun_failed_jobs", "Re-run only the failed jobs in a workflow run.", R + [RUN_ID]),
    ("cancel_workflow_run", "Cancel a workflow run.", R + [RUN_ID]),
    ("delete_workflow_run_logs", "Delete logs for a workflow run.", R + [RUN_ID]),
    ("get_workflow_run_usage", "Get usage metrics for a workflow run.", R + [RUN_ID]),
    (
        "get_workflow_run_logs",
        "Download logs for a specific workflow run (EXPENSIVE: downloads all logs as a ZIP).",
        R + [RUN_ID],
    ),
    ("list_workflow_run_artifacts", "List artifacts for a workflow run.", R + [RUN_ID, PAGE, PER_PAGE]),
    (
        "download_workflow_run_artifact",
        "Get download URL for a workflow run artifact.",
        R + [("artifact_id", "int", True, "The unique identifier of the artifact")],
    ),
    # --- Repositories, files, branches, commits ------------------------------
    ("search_repositories", "Search for GitHub repositories.", [QUERY, PAGE, PER_PAGE]),
    (
        "create_repository",
        "Create a new GitHub repository in your account.",
        [
            ("name", "str", True, "Repository name"),
            ("description", "str", False, "Repository description"),
            ("private", "bool", False, "Whether repo should be private"),
            ("autoInit", "bool", False, "Initialize with README"),
        ],
    ),
    (
        "fork_repository",
        "Fork a GitHub repository to your account or specified organization.",
        R + [("organization", "str", False, "Organization to fork to")],
    ),
    (
        "get_file_contents",
        "Get the contents of a file or directory from a GitHub repository.",
        R
        + [
            ("path", "str", False, "Path to file/directory (directories must end with a slash '/')"),
            ("ref", "str", False, "Accepts optional git refs such as refs/tags/{tag}, refs/heads/{branch}"),
            ("sha", "str", False, "Accepts optional commit SHA. If specified, it will be used instead of ref"),
        ],
    ),
    (
        "create_or_update_file",
        (
            "Create or update a single file in a GitHub repository. If updating, you must "
            "provide the SHA of the file you want to update."
        ),
        R
        + [
            ("path", "str", True, "Path where to create/update the file"),
            ("content", "str", True, "Content of the file"),
            ("message", "str", True, "Commit message"),
            ("branch", "str", True, "Branch to create/update the file in"),
            ("sha", "str", False, "Required if updating an existing file. The blob SHA of the file being replaced."),
        ],
    ),
    (
        "delete_file",
        "Delete a file from a GitHub repository.",
        R
        + [
            ("path", "str", True, "Path to the file to delete"),
            ("message", "str", True, "Commit message"),
            ("branch", "str", True, "Branch to delete the file from"),
        ],
    ),
    (
        "push_files",
        "Push multiple files to a GitHub repository in a single commit.",
        R
        + [
            ("branch", "str", True, "Branch to push to"),
            ("files", "list", True, "Array of file objects to push, each with path and content"),
            ("message", "str", True, "Commit message"),
        ],
    ),
    (
        "create_branch",
        "Create a new branch in a GitHub repository.",
        R
        + [
            ("branch", "str", True, "Name for new branch"),
            ("from_branch", "str", False, "Source branch (defaults to repo default)"),
        ],
    ),
    ("list_branches", "List branches in a GitHub repository.", R + [PAGE, PER_PAGE]),
    (
        "list_commits",
        (
            "Get list of commits of a branch in a GitHub repository. Returns at least 30 results per page "
            "by default, but can return more if specified using the perPage parameter (up to 100)."
        ),
        R
        + [
            ("sha", "str", False, "Commit SHA, branch or tag name to list commits of"),
            ("author", "str", False, "Author username or email address to filter commits by"),
            PAGE,
            PER_PAGE,
        ],
    ),
    (
        "get_commit",
        "Get details for a commit from a GitHub repository.",
        R + [("sha", "str", True, "Commit SHA, branch name, or tag name"), PAGE, PER_PAGE],
    ),
    ("list_tags", "List git tags in a GitHub repository.", R + [PAGE, PER_PAGE]),
    ("get_tag", "Get details about a specific git tag in a GitHub repository.", R + [("tag", "str", True, "Tag name")]),
    ("list_releases", "List releases in a GitHub repository.", R + [PAGE, PER_PAGE]),
    ("get_latest_release", "Get the latest release in a GitHub repository.", R),
    (
        "get_release_by_tag",
        "Get a specific release by its tag name in a GitHub repository.",
        R + [("tag", "str", True, "Tag name (e.g., 'v1.0.0')")],
    ),
    ("list_repository_collaborators", "List collaborators of a repository.", R + [PAGE, PER_PAGE]),
    ("list_repository_topics", "List the topics of a repository.", R),
    (
        "list_starred_repositories",
        "List starred repositories of the authenticated user or a specified user.",
        [
            ("username", "str", False, "Username to list starred repositories for"),
            SORT,
            ("direction", "str", False, "The direction to sort the results by"),
            PAGE,
            PER_PAGE,
        ],
    ),
    ("star_repository", "Star a GitHub repository.", R),
    ("unstar_repository", "Unstar a GitHub repository.", R),
    # --- Search, users, orgs -------------------------------------------------
    (
        "search_code",
        (
            "Fast and precise code search across ALL GitHub repositories using GitHub's native search "
            "engine. Best for finding exact symbols, functions, classes, or specific code patterns."
        ),
        [QUERY, SORT, ORDER, PAGE, PER_PAGE],
    ),
    (
        "search_users",
        "Find GitHub users by username, real name, or other profile information.",
        [QUERY, SORT, ORDER, PAGE, PER_PAGE],
    ),
    (
        "search_orgs",
        "Find GitHub organizations by name, location, or other organization metadata.",
        [QUERY, SORT, ORDER, PAGE, PER_PAGE],
    ),
    (
        "get_me",
        (
            "Get details of the authenticated GitHub user. Use this when a request is about the user's own "
            "profile for GitHub."
        ),
        [],
    ),
    (
        "get_teams",
        "Get details of the teams the user is a member of.",
        [("user", "str", False, "Username to get teams for")],
    ),
    (
        "get_team_members",
        "Get member usernames of a specific team in an organization.",
        [
            ("org", "str", True, "Organization login (owner) that contains the team"),
            ("team_slug", "str", True, "Team slug"),
        ],
    ),
    # --- Notifications -------------------------------------------------------
    (
        "list_notifications",
        (
            "Lists all GitHub notifications for the authenticated user, including unread "
            "notifications, mentions, review requests, assignments, and updates on issues or pull requests."
        ),
        [
            (
                "filter",
                "str",
                False,
                "Filter notifications: 'default', 'include_read_notifications' or 'only_participating'",
            ),
            ("since", "str", False, "Only show notifications updated after the given time (ISO 8601 format)"),
            ("before", "str", False, "Only show notifications updated before the given time (ISO 8601 format)"),
            ("owner", "str", False, "Optional repository owner"),
            ("repo", "str", False, "Optional repository name"),
            PAGE,
            PER_PAGE,
        ],
    ),
    (
        "get_notification_details",
        "Get detailed information for a specific GitHub notification.",
        [("notificationID", "str", True, "The ID of the notification")],
    ),
    (
        "dismiss_notification",
        "Dismiss a notification by marking it as read or done.",
        [("threadID", "str", True, "The ID of the notification thread"), ("state", "str", False, "'read' or 'done'")],
    ),
    (
        "mark_all_notifications_read",
        "Mark all notifications as read.",
        [
            ("lastReadAt", "str", False, "Describes the last point that notifications were checked (ISO 8601)"),
            ("owner", "str", False, "Optional repository owner"),
            ("repo", "str", False, "Optional repository name"),
        ],
    ),
    (
        "manage_notification_subscription",
        "Manage a notification subscription: ignore, watch, or delete.",
        [
            ("notificationID", "str", True, "The ID of the notification thread"),
            ("action", "str", True, "Action to perform: 'ignore', 'watch' or 'delete'"),
        ],
    ),
    (
        "manage_repository_notification_subscription",
        "Manage a repository notification subscription.",
        R + [("action", "str", True, "Action to perform: 'ignore', 'watch' or 'delete'")],
    ),
    # --- Security ------------------------------------------------------------
    (
        "list_code_scanning_alerts",
        "List code scanning alerts in a GitHub repository.",
        R
        + [
            ("state", "str", False, "Filter code scanning alerts by state: 'open', 'closed', 'dismissed' or 'fixed'"),
            ("severity", "str", False, "Filter code scanning alerts by severity"),
            ("tool_name", "str", False, "The name of the tool used for code scanning"),
            ("ref", "str", False, "The Git reference for the results you want to list"),
        ],
    ),
    (
        "get_code_scanning_alert",
        "Get details of a specific code scanning alert in a GitHub repository.",
        R + [("alertNumber", "int", True, "The number of the alert")],
    ),
    (
        "list_secret_scanning_alerts",
        "List secret scanning alerts in a GitHub repository.",
        R
        + [
            ("state", "str", False, "Filter by state: 'open' or 'resolved'"),
            ("secret_type", "str", False, "A comma-separated list of secret types to return"),
            ("resolution", "str", False, "Filter by resolution"),
        ],
    ),
    (
        "get_secret_scanning_alert",
        "Get details of a specific secret scanning alert in a GitHub repository.",
        R + [("alertNumber", "int", True, "The number of the alert")],
    ),
    (
        "list_dependabot_alerts",
        "List dependabot alerts in a GitHub repository.",
        R
        + [
            (
                "state",
                "str",
                False,
                "Filter dependabot alerts by state: 'open', 'fixed', 'dismissed' or 'auto_dismissed'",
            ),
            ("severity", "str", False, "Filter dependabot alerts by severity"),
        ],
    ),
    (
        "get_dependabot_alert",
        "Get details of a specific dependabot alert in a GitHub repository.",
        R + [("alertNumber", "int", True, "The number of the alert")],
    ),
    (
        "list_global_security_advisories",
        "List global security advisories from GitHub.",
        [
            ("ghsaId", "str", False, "Filter by GitHub Security Advisory ID (format: GHSA-xxxx-xxxx-xxxx)"),
            ("type", "str", False, "Advisory type"),
            ("ecosystem", "str", False, "Filter by package ecosystem"),
            ("severity", "str", False, "Filter by severity"),
            ("cveId", "str", False, "Filter by CVE ID"),
            ("published", "str", False, "Filter by publish date or date range (ISO 8601)"),
        ],
    ),
    # --- Discussions, gists, projects, labels, milestones --------------------
    (
        "list_discussions",
        "List discussions for a repository or organisation.",
        R + [("category", "str", False, "Optional filter by discussion category ID"), PAGE, PER_PAGE],
    ),
    (
        "get_discussion",
        "Get a specific discussion by ID.",
        R + [("discussionNumber", "int", True, "Discussion Number")],
    ),
    (
        "get_discussion_comments",
        "Get comments from a discussion.",
        R + [("discussionNumber", "int", True, "Discussion Number")],
    ),
    (
        "list_gists",
        "List gists for a user.",
        [
            ("username", "str", False, "GitHub username"),
            ("since", "str", False, "Only gists updated after this time"),
            PAGE,
            PER_PAGE,
        ],
    ),
    (
        "create_gist",
        "Create a new gist.",
        [
            ("filename", "str", True, "Filename for simple single-file gist creation"),
            ("content", "str", True, "Content for simple single-file gist creation"),
            ("description", "str", False, "Description of the gist"),
            ("public", "bool", False, "Whether the gist is public"),
        ],
    ),
    (
        "update_gist",
        "Update an existing gist.",
        [
            ("gist_id", "str", True, "ID of the gist to update"),
            ("filename", "str", True, "Filename to update or create"),
            ("content", "str", True, "Content for the file"),
            ("description", "str", False, "Updated description of the gist"),
        ],
    ),
    (
        "list_projects",
        "List Projects for a user or organization.",
        [
            ("owner_type", "str", True, "Owner type: 'user' or 'org'"),
            ("owner", "str", True, "Owner login"),
            ("query", "str", False, "Filter projects by a search query"),
        ],
    ),
    (
        "get_project_item",
        "Get a specific Project item for a user or org.",
        [
            ("owner_type", "str", True, "Owner type"),
            ("owner", "str", True, "Owner login"),
            ("project_number", "int", True, "The project's number"),
            ("item_id", "int", True, "The item's ID"),
        ],
    ),
    (
        "add_project_item",
        "Add a specific Project item for a user or org.",
        [
            ("owner_type", "str", True, "Owner type"),
            ("owner", "str", True, "Owner login"),
            ("project_number", "int", True, "The project's number"),
            ("item_type", "str", True, "'issue' or 'pull_request'"),
            ("item_id", "int", True, "The numeric ID of the issue or pull request to add to the project"),
        ],
    ),
    ("list_labels", "List labels in a repository.", R + [PAGE, PER_PAGE]),
    (
        "create_label",
        "Create a new label in a repository.",
        R
        + [
            ("name", "str", True, "Label name"),
            ("color", "str", True, "Hex colour without #"),
            ("description", "str", False, "Label description"),
        ],
    ),
    (
        "list_milestones",
        "List milestones in a repository.",
        R + [("state", "str", False, "'open', 'closed' or 'all'"), PAGE, PER_PAGE],
    ),
]

# Destructive tools the Code Mode bridge refuses even though the server offers them.
DENIED_IN_CODE_MODE = {
    "delete_file",
    "delete_workflow_run_logs",
    "delete_pending_pull_request_review",
    "merge_pull_request",
    "create_repository",
    "fork_repository",
    "push_files",
    "create_or_update_file",
}
