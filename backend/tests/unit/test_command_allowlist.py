from app.policies import command_allowlist as allow

LAB = frozenset({"echo", "python"})
PARTNER = frozenset({"echo"})


def test_granted_commands_pass():
    assert allow.evaluate("echo", ["hi"], None, LAB).allowed
    assert allow.evaluate("python", [], "print(1)", LAB).allowed


def test_unknown_and_forbidden_commands_return_identical_denials():
    unknown = allow.evaluate("rm", [], None, LAB)
    forbidden = allow.evaluate("python", [], "print(1)", PARTNER)
    assert not unknown.allowed and not forbidden.allowed
    assert unknown.code == forbidden.code == "COMMAND_NOT_ALLOWED"
    assert unknown.message == forbidden.message


def test_echo_refuses_code_and_too_many_args_and_nul():
    assert allow.evaluate("echo", [], "print(1)", LAB).code == "ARGUMENTS_NOT_ALLOWED"
    assert allow.evaluate("echo", ["x"] * 21, None, LAB).code == "ARGUMENTS_NOT_ALLOWED"
    assert allow.evaluate("echo", ["a\x00b"], None, LAB).code == "ARGUMENTS_NOT_ALLOWED"


def test_python_requires_code_and_refuses_arguments():
    assert allow.evaluate("python", [], None, LAB).code == "CODE_REQUIRED"
    assert allow.evaluate("python", [], "   \n", LAB).code == "CODE_REQUIRED"
    assert allow.evaluate("python", ["x"], "print(1)", LAB).code == "ARGUMENTS_NOT_ALLOWED"
    assert allow.evaluate("python", [], "print(1)\x00", LAB).code == "ARGUMENTS_NOT_ALLOWED"


def test_catalog_entries_are_fixed_templates():
    for spec in allow.COMMANDS.values():
        assert "{" not in spec.argv_template and "sh -c" not in spec.argv_template
