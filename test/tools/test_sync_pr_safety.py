"""通过下游同步命令验证拒绝条件，所有 Git 写入限于临时仓库。"""

import test_sync_pr as fixture


class Safety(fixture.Fixture):
    def reject_prepare(self, error, repo=fixture.REPO):
        self.sync("prepare", "--from-version", "v1.0.0", repo=repo, error=error)
        self.assertEqual(self.writes, [])
        self.assertEqual(fixture.git(self.project, "branch", "--show-current"), "stable")
        self.assertFalse((self.project / fixture.LOCK).exists())

    def test_rejects_wrong_repository_and_protected_template(self):
        self.reject_prepare("下游 origin", repo="team/other")
        template = "kk-dark/Hub-Template"
        fixture.git(self.project, "remote", "set-url", "origin", f"https://github.com/{template}.git")
        self.reject_prepare("模板", repo=template)

    def test_dirty_default_branch_keeps_local_edits(self):
        fixture.write(self.project, "AGENTS.md", "未提交的项目约定\n")
        self.reject_prepare("不干净")
        self.assertEqual((self.project / "AGENTS.md").read_bytes(), "未提交的项目约定\n".encode())

    def change_downstream_base(self, path, text):
        fixture.write(self.project, path, text)
        fixture.git(self.project, "commit", "-qam", "项目定制")
        fixture.git(self.project, "push", "-q", str(self.remote), "stable")
        self.base = fixture.git(self.project, "rev-parse", "HEAD")

    def test_conflict_does_not_create_issue_or_overwrite_project(self):
        self.change_downstream_base("AGENTS.md", "项目自定入口\n")
        self.reject_prepare("冲突  AGENTS.md")
        self.assertEqual((self.project / "AGENTS.md").read_bytes(), "项目自定入口\n".encode())

    def test_missing_required_setting_blocks_preparation(self):
        settings = fixture.SETTINGS.replace("version_docs = false\n", "")
        self.change_downstream_base("docs/project/settings.toml", settings)
        self.reject_prepare("release.version_docs")

    def test_existing_remote_branch_without_issue_is_not_claimed(self):
        commit = fixture.git(self.source, "rev-parse", "v1.1.0")
        branch = f"chore/sync-template-v1-1-0-{commit[:12]}"
        fixture.git(self.remote, "branch", branch, "stable")
        self.reject_prepare("未找到对应下游 Issue")
        self.assertEqual(fixture.git(self.remote, "rev-parse", branch), self.base)
        self.assertEqual(fixture.git(self.project, "branch", "--list", branch), "")

    def test_publish_requires_current_sha_and_only_planned_changes(self):
        self.sync("prepare", "--from-version", "v1.0.0")
        fixture.git(self.project, "commit", "-qm", "chore(sync): 模板更新")
        proof = ("--from-version", "v1.0.0", "--validation", "git diff --check 通过", "--notes", "保留项目规则")
        self.sync("publish", *proof, error="SHA")
        self.sync("publish", *proof, "--sha", self.base, error="SHA")

        fixture.write(self.project, "README.md", "计划外修改\n")
        fixture.git(self.project, "commit", "-qam", "无关更改")
        sha = fixture.git(self.project, "rev-parse", "HEAD")
        self.sync("publish", *proof, "--sha", sha, error="提交范围")
        fixture.git(self.project, "revert", "--no-edit", sha)
        reverted = fixture.git(self.project, "rev-parse", "HEAD")
        self.sync("publish", *proof, "--sha", reverted, error="提交历史")
        self.assertEqual(self.writes, ["issue"])
        self.assertIsNone(self.pr)

    def test_finish_checks_remote_branch_independently_of_cached_pr(self):
        self.publish()
        fixture.git(self.remote, "update-ref", "refs/heads/" + self.pr["headRefName"], self.base)
        original = self.github

        def cached(args, data):
            return self.pr if args[:2] == ["pr", "view"] else original(args, data)

        self.github = cached
        self.finish(error="远端工作分支")
        self.assertEqual(self.writes, ["issue", "push", "pr"])

    def test_rejects_extra_closing_keywords_before_push(self):
        self.sync("prepare")
        fixture.git(self.project, "commit", "-qm", "chore(sync): 模板更新")
        sha = fixture.git(self.project, "rev-parse", "HEAD")
        self.sync("publish", "--sha", sha, "--validation", "通过", "--notes", "Closes #99", error="关单")
        self.assertEqual(self.writes, ["issue"])

    def test_finish_checks_actual_closing_issue_in_downstream(self):
        self.publish()
        self.closing[0]["url"] = "https://github.com/another/project/issues/7"
        self.finish(error="关联 Issue")
        self.assertEqual(self.writes, ["issue", "push", "pr"])

    def test_publish_rejects_executable_bit_added_to_a_planned_file(self):
        self.sync("prepare", "--from-version", "v1.0.0")
        # 在所有平台复现工作区不跟踪执行位、提交树却携带模式变化的情况。
        fixture.git(self.project, "config", "core.filemode", "false")
        fixture.git(self.project, "update-index", "--chmod=+x", "AGENTS.md")
        fixture.git(self.project, "commit", "-qm", "模板更新夹带执行位")
        sha = fixture.git(self.project, "rev-parse", "HEAD")
        self.assertTrue(fixture.git(self.project, "ls-tree", sha, "AGENTS.md").startswith("100755 "))
        self.sync("publish", "--from-version", "v1.0.0", "--sha", sha, "--validation", "git diff --check 通过",
                  "--notes", "保留项目规则", error="文件模式")
        self.assertEqual(self.writes, ["issue"])
        self.assertIsNone(self.pr)
