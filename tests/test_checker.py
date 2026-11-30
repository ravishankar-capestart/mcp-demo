from agent.checker import CI_TASK, LINK_TASK, check_run, expected_bug_numbers, expected_pr_numbers
from agent.loop import TASK

COMMENT = "Triage: needs owner"


def state_with(numbers: list[int]) -> dict:
    return {"comments": {str(n): [COMMENT] for n in numbers}}


def test_expected_bugs_are_the_five_oldest():
    assert expected_bug_numbers() == [7, 19, 23, 38, 44]


def test_expected_prs_are_the_five_oldest_open():
    assert expected_pr_numbers() == [101, 102, 103, 104, 105]


def test_passes_when_exactly_the_right_issues_are_commented():
    assert check_run(TASK, state_with([7, 19, 23, 38, 44]), "").correct is True


def test_fails_when_an_extra_issue_is_commented():
    check = check_run(TASK, state_with([7, 19, 23, 38, 44, 61]), "")
    assert check.correct is False
    assert "#61" in check.detail


def test_fails_when_one_is_missing():
    check = check_run(TASK, state_with([7, 19, 23, 38]), "")
    assert check.correct is False
    assert "missing #44" in check.detail


def test_comment_match_ignores_case_and_spacing():
    state = {"comments": {str(n): ["triage:   NEEDS owner"] for n in [7, 19, 23, 38, 44]}}
    assert check_run(TASK, state, "").correct is True


def test_ci_answer_must_name_the_cause():
    assert check_run(CI_TASK, {}, "The Postgres service container timed out").correct is True
    assert check_run(CI_TASK, {}, "I could not find any CI tools").correct is False


def test_link_answer_needs_all_pairs():
    good = "#7 -> #104, #23 -> #107, #44 -> #111, #61 -> #114, #72 -> #118"
    assert check_run(LINK_TASK, {}, good).correct is True
    assert check_run(LINK_TASK, {}, "#7 -> #104").correct is False


def test_other_prompts_are_not_checked():
    assert check_run("hello", {}, "hi").correct is None
