import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "whiplash", "scripts", "triage.py")
CASES = os.path.join(ROOT, "evals", "cases")

sys.path.insert(0, os.path.dirname(SCRIPT))
import triage  # noqa: E402


def list_case_dirs():
    return sorted(
        name
        for name in os.listdir(CASES)
        if os.path.isfile(os.path.join(CASES, name, "case.json"))
    )


def load_case(case_id):
    with open(os.path.join(CASES, case_id, "case.json"), encoding="utf-8") as f:
        return json.load(f)


def run_case(case_id):
    diff_path = os.path.join(CASES, case_id, "change.diff")
    out = subprocess.run(
        [sys.executable, SCRIPT, "--diff", diff_path],
        stdout=subprocess.PIPE,
        universal_newlines=True,
        check=True,
    ).stdout
    return json.loads(out)


def names(result):
    return [l["name"] for l in result["lenses"]]


class TriageCases(unittest.TestCase):
    def test_lens_cap_respected(self):
        r = run_case("01-refund-endpoint")
        risk_lenses = [l for l in r["lenses"] if l["name"] != "requirements"]
        self.assertLessEqual(len(risk_lenses), triage.DEFAULT_MAX_LENSES)

    def test_conditional_requirements_outside_max_lenses(self):
        with open(os.path.join(CASES, "01-refund-endpoint", "change.diff"), encoding="utf-8") as f:
            d = f.read()
        with_ticket = triage.analyze(d, max_lenses=2, has_ticket=True)
        w_names = names(with_ticket)
        self.assertIn("requirements", w_names)
        self.assertEqual(len([n for n in w_names if n != "requirements"]), 2)
        no_ticket = triage.analyze(d, max_lenses=2, has_ticket=False)
        n_names = names(no_ticket)
        self.assertNotIn("requirements", n_names)
        self.assertEqual(len(n_names), 2)

    def test_requirements_always_present_on_review(self):
        for case in ("01-refund-endpoint", "02-clean-change", "03-style-noise-only"):
            self.assertIn("requirements", names(run_case(case)))

    def test_clean_change_is_cheap(self):
        r = run_case("02-clean-change")
        self.assertLessEqual(len(r["lenses"]), 2)

    def test_empty_diff_skips(self):
        self.assertEqual(triage.analyze("")["verdict"], "skip")

    def test_peer_flag_marks_review_read_only(self):
        for case in ("01-refund-endpoint", "04-docs-only"):
            diff_path = os.path.join(CASES, case, "change.diff")
            out = subprocess.run(
                [sys.executable, SCRIPT, "--diff", diff_path, "--peer", "--no-ticket"],
                stdout=subprocess.PIPE,
                universal_newlines=True,
                check=True,
            ).stdout
            result = json.loads(out)
            self.assertEqual(result["review_mode"], "peer", case)
            self.assertEqual(result["fixes"], "none", case)
        self.assertNotIn("fixes", run_case("01-refund-endpoint"))

    def test_focused_lens_selects_only_that_lens_and_its_risk_map(self):
        with open(os.path.join(CASES, "01-refund-endpoint", "change.diff"), encoding="utf-8") as f:
            d = f.read()
        res = triage.analyze(d, focused_lens="security")
        self.assertEqual(names(res), ["security"])
        self.assertEqual(res["focused_lens"], "security")
        self.assertTrue(res["risk_map"])
        self.assertTrue(all(e["lens"] == "security" for e in res["risk_map"]))
        with self.assertRaises(ValueError):
            triage.analyze(d, focused_lens="not-a-lens")

    def test_risk_map_per_lens_cap_keeps_later_lenses_visible(self):
        chunks = []
        for i in range(14):
            chunks.append(
                "diff --git a/app/f%d.py b/app/f%d.py\n"
                "--- a/app/f%d.py\n+++ b/app/f%d.py\n"
                "@@ -1 +1 @@\n+subprocess.run(cmd, shell=True)\n" % (i, i, i, i)
            )
        chunks.append(
            "diff --git a/migrations/001_idx.sql b/migrations/001_idx.sql\n"
            "--- a/migrations/001_idx.sql\n+++ b/migrations/001_idx.sql\n"
            "@@ -1 +1 @@\n+CREATE INDEX idx_a ON orders (a);\n"
        )
        res = triage.analyze("".join(chunks))
        security_entries = [e for e in res["risk_map"] if e["lens"] == "security"]
        self.assertLessEqual(len(security_entries), triage.MAX_RISK_PER_LENS)
        self.assertTrue(any(e["lens"] == "data" and e["file"] == "migrations/001_idx.sql" for e in res["risk_map"]))


def _make_case_test(case_id, case_data):
    expect = case_data["triage_expect"]

    def test_fn(self):
        result = run_case(case_id)
        lenses = names(result)
        self.assertEqual(result["verdict"], expect["verdict"], "%s verdict mismatch: %r" % (case_id, result))
        for inc in expect.get("lenses_include", []):
            self.assertIn(inc, lenses, "%s missing lens %r (got %r)" % (case_id, inc, lenses))
        for exc in expect.get("lenses_exclude", []):
            self.assertNotIn(exc, lenses, "%s unexpectedly included lens %r (got %r)" % (case_id, exc, lenses))

    test_fn.__name__ = "test_case_" + case_id.replace("-", "_")
    if expect.get("xfail_until"):
        test_fn = unittest.expectedFailure(test_fn)
    return test_fn


for _cid in list_case_dirs():
    _data = load_case(_cid)
    _fn = _make_case_test(_cid, _data)
    setattr(TriageCases, _fn.__name__, _fn)


class TriageRules(unittest.TestCase):
    def diff(self, path, added, removed=()):
        body = "".join("-%s\n" % l for l in removed) + "".join("+%s\n" % l for l in added)
        return "diff --git a/%s b/%s\n--- a/%s\n+++ b/%s\n@@ -1 +1 @@\n%s" % (path, path, path, path, body)

    def lens_names(self, text):
        return [l["name"] for l in triage.analyze(text)["lenses"]]

    def test_removed_assertions_flag_tests(self):
        d = self.diff("tests/test_x.py", ["x = 1"], removed=["assert foo() == 1", "assert bar() == 2"])
        d += self.diff("app/x.py", ["y = 2"])
        self.assertIn("tests", self.lens_names(d))

    def test_skipped_test_flags_tests(self):
        d = self.diff("tests/test_x.py", ["@pytest.mark.skip", "def test_a(): pass"])
        d += self.diff("app/x.py", ["y = 2"])
        self.assertIn("tests", self.lens_names(d))

    def test_removed_public_function_flags_contracts(self):
        d = self.diff("app/api.py", ["# gone"], removed=["def get_user(id):"])
        self.assertIn("contracts", self.lens_names(d))

    def test_dockerfile_flags_release(self):
        d = self.diff("Dockerfile", ["FROM python:3.12"])
        self.assertIn("release", self.lens_names(d))

    def test_env_read_flags_release(self):
        d = self.diff("app/config.py", ["KEY = os.environ['NEW_KEY']"])
        self.assertIn("release", self.lens_names(d))

    def test_dangerous_sink_flags_security(self):
        d = self.diff("app/run.py", ["subprocess.run(cmd, shell=True)"])
        self.assertIn("security", self.lens_names(d))

    def test_one_line_code_change_is_still_reviewed(self):
        d = self.diff("app/logic.py", ["if x > 0:"], removed=["if x >= 0:"])
        self.assertEqual(triage.analyze(d)["verdict"], "review")

    def test_removed_auth_decorator_flags_security(self):
        d = self.diff("app/views.py", ["def delete_item(id): pass"], removed=["@admin_required", "def delete_item(id): pass"])
        res = triage.analyze(d)
        self.assertIn("security", [l["name"] for l in res["lenses"]])
        self.assertTrue(any(e["trigger_kind"] == "removed" and e["lens"] == "security" for e in res["risk_map"]))

    def test_removed_lock_flags_concurrency(self):
        d = self.diff("app/state.py", ["        self.n += 1"], removed=["        with self._lock:", "            self.n += 1"])
        self.assertIn("concurrency", self.lens_names(d))

    def test_removed_rate_limit_flags_security(self):
        d = self.diff("app/login.py", ["def login(): pass"], removed=['@limiter.limit("5/minute")'])
        self.assertIn("security", self.lens_names(d))

    def test_non_code_ci_and_config_scans(self):
        wf = self.diff(".github/workflows/ci.yml", ["on: pull_request_target", '      - run: echo "${{ github.event.pull_request.title }}"'])
        wf_lenses = self.lens_names(wf)
        self.assertIn("security", wf_lenses)
        self.assertIn("release", wf_lenses)
        df = self.diff("Dockerfile", ["RUN curl -sSL https://example.com/install.sh | sh"])
        self.assertIn("security", self.lens_names(df))
        cfg = self.diff("config/prod.yaml", ['api_key: "sk_live_FAKEFAKEFAKE000000"'])
        self.assertIn("security", self.lens_names(cfg))
        ex = self.diff(".env.example", ["API_KEY=replace-me"])
        self.assertNotIn("security", self.lens_names(ex))

    def test_agent_instructions_openapi_and_svg_never_skip(self):
        for path in ("AGENTS.md", "CLAUDE.md", "SKILL.md", "docs/prompts/review.md", "docs/openapi.yaml", "assets/logo.svg"):
            with self.subTest(path=path):
                d = self.diff(path, ["content"])
                self.assertEqual(triage.analyze(d)["verdict"], "review", path)

    def test_hunk_risk_map_has_function_context_and_line_range(self):
        d = (
            "diff --git a/app/db.py b/app/db.py\n"
            "--- a/app/db.py\n"
            "+++ b/app/db.py\n"
            "@@ -10,2 +10,3 @@ def run_query(user):\n"
            "+    return db.execute(f\"SELECT * FROM t WHERE id={user}\")\n"
        )
        res = triage.analyze(d)
        hits = [e for e in res["risk_map"] if e["file"] == "app/db.py" and e["lens"] == "security"]
        self.assertTrue(hits, res["risk_map"])
        self.assertEqual(hits[0]["function_context"], "def run_query(user):")
        self.assertEqual(hits[0]["line_range"], "10")
        self.assertEqual(hits[0]["trigger_kind"], "added")

    def test_rename_and_deletion_handling(self):
        rename_diff = (
            'diff --git "a/app/old name.py" "b/app/new name.py"\n'
            "similarity index 100%\n"
            'rename from "app/old name.py"\n'
            'rename to "app/new name.py"\n'
        )
        res = triage.analyze(rename_diff)
        self.assertEqual(res["stats"]["renamed_files"], 1)
        self.assertTrue(any(e["trigger_kind"] == "rename" and e["file"] == "app/new name.py" for e in res["risk_map"]))

        ns = triage.parse_name_status_z("D\0app/removed.py\0R100\0app/a.py\0app/b.py\0")
        self.assertEqual(len(ns), 2)
        del_res = triage.analyze("", name_status_records=[{"status": "D", "old_path": None, "path": "app/removed.py"}])
        self.assertEqual(del_res["stats"]["deleted_files"], 1)
        self.assertIn("contracts", [l["name"] for l in del_res["lenses"]])
        self.assertTrue(any(e["trigger_kind"] == "deleted" for e in del_res["risk_map"]))

    def test_comment_stripping_avoids_prose_noise(self):
        d = self.diff("app/notes.py", ["# TODO: requests.get(url) later", "# os.environ['X']"])
        lenses = self.lens_names(d)
        self.assertNotIn("reliability", lenses)
        self.assertNotIn("release", lenses)
        self.assertIn("maintainability", lenses)

    def test_small_test_change_gets_light_budget(self):
        d = self.diff("tests/test_x.py", ["assert add(1, 2) == 3"])
        res = triage.analyze(d, has_ticket=False)
        self.assertEqual(res["review_budget"]["effort"], "light")
        self.assertEqual(res["review_budget"]["isolation"], "sequential")
        self.assertEqual([l["name"] for l in res["lenses"]], ["tests"])

    def test_small_security_change_stays_standard(self):
        d = self.diff("app/run.py", ["subprocess.run(cmd, shell=True)"])
        res = triage.analyze(d, has_ticket=False)
        self.assertEqual(res["review_budget"]["effort"], "standard")
        self.assertEqual(res["review_budget"]["isolation"], "independent")

    def test_large_or_migration_change_gets_deep_budget(self):
        mig = self.diff("migrations/001_idx.sql", ["CREATE INDEX idx_a ON orders (a);"])
        res = triage.analyze(mig, has_ticket=False)
        self.assertEqual(res["review_budget"]["effort"], "deep")
        self.assertIn("migration or deploy file", res["review_budget"]["reason"])

        big = self.diff("app/big.py", ["x = %d" % i for i in range(301)])
        res = triage.analyze(big, has_ticket=False)
        self.assertEqual(res["review_budget"]["effort"], "deep")
        self.assertIn("large diff", res["review_budget"]["reason"])

    def test_removed_high_risk_logic_gets_deep_budget(self):
        d = self.diff(
            "app/views.py",
            ["def delete_item(id): pass"],
            removed=["@admin_required", "def delete_item(id): pass"],
        )
        res = triage.analyze(d, has_ticket=False)
        self.assertEqual(res["review_budget"]["effort"], "deep")
        self.assertIn("removed security logic", res["review_budget"]["reason"])

    def test_strong_lens_signal_gets_deep_budget(self):
        d = self.diff(
            "app/views.py",
            ['@app.route("/run")', "def run():", "    subprocess.run(cmd, shell=True)"],
        )
        res = triage.analyze(d, has_ticket=False)
        self.assertEqual(res["review_budget"]["effort"], "deep")
        self.assertIn("strong lens signal: security 4", res["review_budget"]["reason"])
        self.assertIn("security", self.lens_names(d))

    def test_ecosystem_deploy_and_contract_patterns(self):
        for deploy_path in ("fly.toml", "nginx.conf", "infra/main.bicep", "flake.nix"):
            with self.subTest(path=deploy_path):
                self.assertIn("release", self.lens_names(self.diff(deploy_path, ["x = 1"])))
        self.assertIn("contracts", self.lens_names(self.diff("schemas/asyncapi.yaml", ["asyncapi: 3.0.0"])))
        rename_key = self.diff("packages/api/user.py", ['return {"username": u}'], removed=['return {"userName": u}'])
        self.assertIn("contracts", self.lens_names(rename_key))
        race = self.diff("app/coupons.py", ["if not Coupon.exists(u, c):", "    Coupon.create(u, c)"])
        self.assertIn("concurrency", self.lens_names(race))

    def test_security_path_trigger_ignores_generic_substrings(self):
        self.assertNotIn("security", self.lens_names(self.diff("app/tokens.go", ["x = 1"])))
        self.assertNotIn("security", self.lens_names(self.diff("app/author.py", ["x = 1"])))
        for path in ("app/auth/service.go", "app/token_store.go", "config/secrets.yaml", "app/passwords.py"):
            with self.subTest(path=path):
                self.assertIn("security", self.lens_names(self.diff(path, ["x = 1"])))

    def test_plain_async_does_not_select_concurrency(self):
        d = self.diff(
            "web/src/routes/invoices.ts",
            ["async function load() {", "  await work();", "}"],
        )
        res = triage.analyze(d, has_ticket=False)
        self.assertNotIn("concurrency", [l["name"] for l in res["lenses"]])
        self.assertFalse(any(e["lens"] == "concurrency" for e in res["risk_map"]))

    def test_concurrency_primitive_still_selects_concurrency(self):
        d = self.diff("worker/pool.go", ["var mu sync.Mutex", "go func() { work() }()"])
        self.assertIn("concurrency", self.lens_names(d))

    def test_comment_async_does_not_select_concurrency(self):
        d = self.diff("web/src/load.ts", ["// async await later", "export const x = 1"])
        self.assertNotIn("concurrency", self.lens_names(d))


if __name__ == "__main__":
    unittest.main()
