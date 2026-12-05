"""The staging evaluation harness (scripts/staging_eval.py): it refuses production, isolates every store, labels
its evidence, never writes the model key, and its deterministic checks really fail. The scripted run here is
`scripted-model` evidence of the harness plumbing only; it says nothing about any real model."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("staging_eval", ROOT / "scripts" / "staging_eval.py")
se = importlib.util.module_from_spec(spec)
spec.loader.exec_module(se)


NO_MARKERS = (lambda p: False)
HOST = (lambda: "stage-1")
STAGING = {"AGOS_ENV": "staging", "AGOS_EVAL_STAGING": "1", "AGOS_EVAL_MODEL": "m", "AGOS_EVAL_API_KEY": "k" * 20}


def _read(content):
    def read(p):
        if content is None:
            raise FileNotFoundError(p)
        return content
    return read


@pytest.mark.parametrize("env,model,out,why", [
    ({"AGOS_ENV": "production"}, "scripted", "/tmp/x", "production"),
    ({"AGOS_ENV": "PROD"}, "scripted", "/tmp/x", "production"),
    ({}, "real", "/tmp/x", "AGOS_ENV=staging"),                              # AGOS_ENV absent: not a staging identity
    ({"AGOS_ENV": "dev", "AGOS_EVAL_STAGING": "1"}, "real", "/tmp/x", "AGOS_ENV=staging"),
    ({"AGOS_ENV": "staging"}, "real", "/tmp/x", "AGOS_EVAL_STAGING"),
    ({**STAGING, "AGOS_EVAL_MODEL": ""}, "real", "/tmp/x", "AGOS_EVAL_MODEL"),
    ({**STAGING, "AGOS_EVAL_API_KEY": ""}, "real", "/tmp/x", "AGOS_EVAL_API_KEY"),
    ({**STAGING, "SUPABASE_URL": "https://x"}, "real", "/tmp/x", "production credentials"),
    ({**STAGING, "TELEGRAM_BOT_TOKEN": "t"}, "real", "/tmp/x", "production credentials"),
    ({**STAGING, "OPENROUTER_API_KEY": "o"}, "real", "/tmp/x", "production credentials"),
    ({}, "scripted", "/data/eval", "production data path"),
    ({}, "scripted", "/opt/agos-project/eval", "production data path"),
])
def test_guard_refuses(env, model, out, why):
    with pytest.raises(se.Refused, match=why):
        se.guard(model, Path(out), env, exists=NO_MARKERS, read=_read("agos-staging stage-1"), hostname=HOST)


@pytest.mark.parametrize("marker", ["/opt/agos-project", "/data/vault"])
@pytest.mark.parametrize("model,env", [("scripted", {}), ("real", STAGING)])
def test_guard_refuses_a_host_with_production_markers(marker, model, env):
    with pytest.raises(se.Refused, match="production markers"):
        se.guard(model, Path("/tmp/x"), env, exists=lambda p: p == marker, read=_read("agos-staging stage-1"),
                 hostname=HOST)


@pytest.mark.parametrize("content,why", [(None, "no staging marker"), ("agos-staging other-host", "not for this host"),
                                         ("staging", "not for this host"), ("", "not for this host")])
def test_real_model_needs_the_host_bound_staging_marker(content, why):
    with pytest.raises(se.Refused, match=why):
        se.guard("real", Path("/tmp/x"), STAGING, exists=NO_MARKERS, read=_read(content), hostname=HOST)


def test_guard_allows_staging():
    se.guard("scripted", Path("/tmp/agos-eval"), {}, exists=NO_MARKERS)
    se.guard("real", Path("/tmp/agos-eval"), STAGING, exists=NO_MARKERS, read=_read("agos-staging stage-1\n"),
             hostname=HOST)


def test_a_refusal_exits_3_and_never_imports_the_app(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "staging_eval.py"), "--model", "real", "--out",
                        str(tmp_path)], env={k: v for k, v in os.environ.items() if not k.startswith("AGOS_")},
                       capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert r.returncode == 3 and "refused" in r.stderr
    assert not (tmp_path / "staging_eval.json").exists()


@pytest.mark.parametrize("only,why", [("reseacher", "unknown case"), ("analyst,nope", "unknown case"),
                                      ("MULTI", "unknown case")])
def test_unknown_or_empty_selection_is_refused(only, why):
    with pytest.raises(se.Refused, match=why):
        se.select(only)


def test_selection():
    roles, multi = se.select("")
    assert len(roles) == 9 and multi
    roles, multi = se.select("multi")
    assert roles == [] and multi
    roles, multi = se.select(" analyst , writer ")
    assert [c["role"] for c in roles] == ["analyst", "writer"] and not multi


def _case(**kw):
    c = {"status": "done", "error": None, "tasks": {"t1": {"status": "done"}}, "failures": [],
         "receipts": {"summary": {"chain_ok": True}}, "checks": {"contains_any": {"result": "pass"}}}
    c.update(kw)
    return c


@pytest.mark.parametrize("kw,verdict,why", [
    ({}, "PASS", None),
    ({"status": "failed"}, "FAIL", "run status"),
    ({"status": "running"}, "FAIL", "run status"),                       # a run cut by the timeout
    ({"error": "TimeoutError: "}, "FAIL", "error"),
    ({"tasks": {"t1": {"status": "failed"}}}, "FAIL", "tasks not done"),
    ({"tasks": {}}, "FAIL", "no task ran"),
    ({"failures": [{"type": "agent_error"}]}, "FAIL", "failure events"),
    ({"receipts": {"summary": {"chain_ok": False}}}, "FAIL", "receipt chain"),
    ({"checks": {"a": {"result": "fail"}}}, "FAIL", "checks failed"),
    ({"checks": {"a": {"result": "pass"}, "b": {"result": "not_run"}}}, "INCOMPLETE", "not run"),
    ({"status": "failed", "checks": {"b": {"result": "not_run"}}}, "FAIL", "run status"),  # fail wins over not_run
])
def test_case_verdict_uses_status_errors_failures_and_receipts(kw, verdict, why):
    v = se.case_verdict(_case(**kw))
    assert v["verdict"] == verdict
    if why:
        assert any(why in w for w in v["why"]), v


@pytest.mark.parametrize("verdicts,want", [([], "INCOMPLETE"), (["PASS"], "PASS"), (["PASS", "INCOMPLETE"], "INCOMPLETE"),
                                           (["INCOMPLETE", "FAIL"], "FAIL"), (["PASS", "PASS"], "PASS")])
def test_overall(verdicts, want):
    assert se.overall([{"verdict": {"verdict": v}} for v in verdicts]) == want
    assert se.EXIT[want] == {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[want]


def _ver(task, ok, score=8):
    return {"type": "verified", "task": task, "pass": ok, "score": score}


@pytest.mark.parametrize("events,tasks,ok", [
    ([_ver("t1", True)], ["t1"], True),
    ([_ver("t1", False)], ["t1"], False),                     # a score alone is not a pass
    ([_ver("t1", True), _ver("t1", False)], ["t1"], False),   # the last verdict counts
    ([_ver("t1", False), _ver("t1", True)], ["t1"], True),    # a retry that passed
    ([_ver("t1", True)], ["t1", "t2"], False),                # every task must be verified
    ([], ["t1"], False),
    ([{"type": "verified", "task": "t1", "score": 9}], ["t1"], False),  # no pass field
])
def test_verifier_check_needs_a_passing_verdict(events, tasks, ok):
    run = {"events": events, "tasks": {t: {} for t in tasks}}
    got = se.check({"verifier": True}, "", run, True)["verifier"]["result"]
    assert got == ("pass" if ok else "fail")


def test_an_unknown_check_fails_not_skips():
    assert se.check({"no_such_check": 1}, "", {}, True)["no_such_check"]["result"] == "fail"


def test_scrub_removes_the_key_everywhere():
    key = "sk-or-v1-" + "a" * 40
    got = se.scrub({"a": f"Bearer {key}", "b": [{"c": key}]}, [key])
    assert key not in json.dumps(got) and got["a"] == "Bearer [REDACTED]"


@pytest.mark.parametrize("spec,text,want", [
    ({"contains_any": ["720"]}, "الناتج 720", "pass"),
    ({"contains_any": ["720"]}, "الناتج 72", "fail"),
    ({"has_url": True}, "بلا رابط", "fail"),
    ({"has_url": True}, "انظر https://example.org/a", "pass"),
    ({"max_words": 3}, "واحد اثنان ثلاثة أربعة", "fail"),
    ({"min_list_items": 3}, "1. أ\n2. ب", "fail"),
    ({"min_list_items": 3}, "1. أ\n2. ب\n3. ج", "pass"),
])
def test_checks_are_deterministic_and_can_fail(spec, text, want):
    k = next(iter(spec))
    assert se.check(spec, text, {"receipts": [], "tasks": {}, "events": []}, True)[k]["result"] == want


def test_tool_check_needs_a_successful_receipt_not_a_claim():
    run = {"receipts": [{"tool": "calculate", "ok": False}], "tasks": {}, "events": []}
    assert se.check({"tool_any": ["calculate"]}, "استخدمت calculate", run, True)["tool_any"]["result"] == "fail"
    run["receipts"].append({"tool": "calculate", "ok": True})
    assert se.check({"tool_any": ["calculate"]}, "", run, True)["tool_any"]["result"] == "pass"


def test_exec_check_is_not_run_without_exec_never_pass():
    r = se.check({"tool_any": ["run_python"], "needs_exec": True}, "", {"receipts": [], "tasks": {}, "events": []}, False)
    assert r == {"tool_any": {"result": "not_run", "why": "code execution is disabled (ALLOW_CODE_EXEC!=1)"}}


def test_nine_roles_are_covered():
    from app.agents import ROLES
    assert [c["role"] for c in se.ROLE_CASES] == list(ROLES)


def test_scripted_run_isolated_labelled_with_receipts(tmp_path):
    """A real subprocess: database and Telegram variables set to production-looking values are stripped before the
    app is imported; the run goes through the real orchestrator, registry and receipt ledger."""
    env = {**os.environ, "SUPABASE_URL": "https://prod.invalid", "SUPABASE_SERVICE_KEY": "x" * 30,
           "TELEGRAM_BOT_TOKEN": "123:" + "A" * 35, "AGOS_VAULT_PATH": "/data/vault/vault.json"}
    env.pop("ALLOW_CODE_EXEC", None)
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "staging_eval.py"), "--model", "scripted",
                        "--out", str(tmp_path), "--only", "researcher,analyst,multi", "--timeout", "120"],
                       env=env, capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 1, r.stdout[-2000:] + r.stderr[-2000:]  # the researcher case fails: exit FAIL
    rep = json.loads((tmp_path / "staging_eval.json").read_text(encoding="utf-8"))
    assert rep["evidence"] == "scripted-model" and rep["model"]["provider"] == "scripted"
    assert rep["network"].startswith("off") and rep["research_manager"] is False
    assert not rep["state_dir"].startswith("/data")
    roles = [c["role"] for c in rep["cases"]]
    assert roles == ["researcher", "analyst", "multi-agent"]
    # the scripted researcher writes a URL but never reads it: a claimed source without a receipt fails
    res = rep["cases"][0]["checks"]
    assert res["has_url"]["result"] == "pass" and res["tool_any"]["result"] == "fail"
    assert rep["totals"] == {"pass": 2 + 2 + 4, "fail": 1, "not_run": 0}
    assert rep["verdict"] == "FAIL" and rep["cases_by_verdict"] == {"PASS": 2, "FAIL": 1, "INCOMPLETE": 0}
    assert rep["cases"][0]["verdict"]["verdict"] == "FAIL"
    for c in rep["cases"][1:]:
        s = c["receipts"]["summary"]
        assert s["chain_ok"] is True and s["by_tool"].get("calculate", 0) >= 1  # a real registry call, receipted
        assert all(v["result"] == "pass" for v in c["checks"].values()), c["checks"]
    multi = rep["cases"][-1]
    assert multi["plan"] == "real planner" and len(multi["tasks"]) >= 2
    assert any(t["verdict"] and t["verdict"]["score"] is not None for t in multi["tasks"].values())
    assert "prod.invalid" not in (tmp_path / "staging_eval.json").read_text(encoding="utf-8")
    md = (tmp_path / "staging_eval.md").read_text(encoding="utf-8")
    assert "scripted-model" in md and "verdict: FAIL" in md


def test_scripted_run_with_a_not_run_check_is_incomplete_not_pass(tmp_path):
    """coder needs code execution; without it the check is not_run and the evaluation is INCOMPLETE (exit 2)."""
    env = {**os.environ}
    env.pop("ALLOW_CODE_EXEC", None)
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "staging_eval.py"), "--model", "scripted",
                        "--out", str(tmp_path), "--only", "coder", "--timeout", "120"],
                       env=env, capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 2, r.stdout[-2000:] + r.stderr[-2000:]
    rep = json.loads((tmp_path / "staging_eval.json").read_text(encoding="utf-8"))
    assert rep["verdict"] == "INCOMPLETE" and rep["cases"][0]["verdict"]["verdict"] == "INCOMPLETE"


def test_scripted_run_passes_only_when_everything_passes(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "staging_eval.py"), "--model", "scripted",
                        "--out", str(tmp_path), "--only", "analyst,multi", "--timeout", "120"],
                       env={**os.environ}, capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    rep = json.loads((tmp_path / "staging_eval.json").read_text(encoding="utf-8"))
    assert rep["verdict"] == "PASS" and all(c["verdict"]["verdict"] == "PASS" for c in rep["cases"])
