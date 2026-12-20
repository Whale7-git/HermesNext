#!/usr/bin/env python3
"""Apply HermesNext stability overlays (HelperTracker team dedup + resting/localItems + Inspector team tab + helper completeness + unanchored live-only + chat lifecycle fixes) to a disposable build checkout."""
import argparse
import json
import pathlib
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from hermesnext_customizations.stability_chat_lifecycle import (
    apply_aside_and_background_stale_fix,
    apply_goal_gateway_scope_fix,
    apply_helper_store_session_reset_fix,
    apply_retryable_turn_error_cleanup,
)
from hermesnext_customizations.stability_common import warning
from hermesnext_customizations.stability_conversation import (
    apply_model_settings_fix,
    apply_resting_and_local_items_fix,
)
from hermesnext_customizations.stability_helper_team import (
    apply_helper_team_completeness_fix,
    apply_helper_team_dedup,
    apply_inspector_team_tab_fix,
)
from hermesnext_customizations.stability_helper_unanchored import (
    apply_helper_team_unanchored_live_fix,
)
from hermesnext_customizations.stability_settled_question import (
    apply_settled_question_missing_anchor_fix,
)
from hermesnext_customizations.stability_push_and_storage import (
    apply_chat_storage_gateway_scope_fix,
    apply_push_apns_reregister_fix,
    apply_push_duplicate_gateway_guard,
    apply_push_widget_and_away_hardening,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=pathlib.Path, default=ROOT)
    parser.add_argument("--report", type=pathlib.Path)
    args = parser.parse_args()

    result = {
        "helper_team_dedup": apply_helper_team_dedup(args.root),
        "resting_and_local_items_fix": apply_resting_and_local_items_fix(args.root),
        "inspector_team_tab_fix": apply_inspector_team_tab_fix(args.root),
        "helper_team_completeness_fix": apply_helper_team_completeness_fix(args.root),
        "helper_team_unanchored_live_fix": apply_helper_team_unanchored_live_fix(args.root),
        "retryable_turn_error_cleanup": apply_retryable_turn_error_cleanup(args.root),
        "aside_and_background_stale_fix": apply_aside_and_background_stale_fix(args.root),
        "goal_gateway_scope_fix": apply_goal_gateway_scope_fix(args.root),
        "helper_store_session_reset_fix": apply_helper_store_session_reset_fix(args.root),
        "push_apns_reregister_fix": apply_push_apns_reregister_fix(args.root),
        "push_duplicate_gateway_guard": apply_push_duplicate_gateway_guard(args.root),
        "push_widget_and_away_hardening": apply_push_widget_and_away_hardening(args.root),
        "chat_storage_gateway_scope_fix": apply_chat_storage_gateway_scope_fix(args.root),
        "model_settings_fix": apply_model_settings_fix(args.root),
        "settled_question_missing_anchor_fix": apply_settled_question_missing_anchor_fix(args.root),
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
    failed = [k for k, v in result.items() if not v]
    if failed:
        print("::error::HermesNext stability overlay failed: " + ", ".join(failed), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
