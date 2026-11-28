import re

from .constants import current_arch, current_os

DEFAULT_FEATURES = {
    "is_demo_user": False,
    "has_custom_resolution": False,
    "has_quick_plays_support": False,
    "is_quick_play_singleplayer": False,
    "is_quick_play_multiplayer": False,
    "is_quick_play_realms": False,
}


def _os_allowed(os_rule: dict | None, system: str, arch: str) -> bool:
    if not os_rule:
        return True
    name = os_rule.get("name")
    if name and name != system:
        return False
    rule_arch = os_rule.get("arch")
    if rule_arch and rule_arch != arch:
        return False
    version_pattern = os_rule.get("version")
    if version_pattern:
        import platform as _platform

        if not re.search(version_pattern, _platform.release()):
            return False
    return True


def _features_allowed(features_rule: dict | None, features: dict) -> bool:
    if not features_rule:
        return True
    for key, expected in features_rule.items():
        if features.get(key, False) != bool(expected):
            return False
    return True


def rules_allow(entry: dict, system: str | None = None, arch: str | None = None, features: dict | None = None) -> bool:
    system = system or current_os()
    arch = arch or current_arch()
    features = features if features is not None else DEFAULT_FEATURES
    rules = entry.get("rules")
    if not rules:
        return True
    allowed = False
    for rule in rules:
        if rule.get("action") not in ("allow", "disallow"):
            continue
        if _os_allowed(rule.get("os"), system, arch) and _features_allowed(rule.get("features"), features):
            allowed = rule["action"] == "allow"
    return allowed
