---
name: doc-phase-guard-init
description: Initialize or reconcile necessary documentation for an existing project when the user requests a documentation baseline, including old projects with missing or outdated docs. 初始化老项目文档或补齐已有项目文档基线。
---

# Doc Phase Guard Init

Use when the user asks to initialize an existing project's documentation. In Codex, invoke `$doc-phase-guard-init`; in Claude Code, invoke `/doc-phase-guard-init`; in DeepSeek Harness, ask the agent to use the `doc-phase-guard-init` skill. A project path, audience, language, or topic can be supplied in the request. Otherwise use the current project and its established documentation language. This workflow is not an automatic prerequisite for ordinary coding or SessionStart.

Initialize useful documentation from inspected evidence, rather than generating empty templates. Work on documentation and the current agent's documentation entry only; do not change application code, tests, dependencies, deployment state, or AGENT_GOAL.md to make descriptions true. In Plan Mode or under write restrictions, provide the proposed document map and pending work without claiming files were created.

## Inspect The Existing Project

- Read repository instructions, existing documentation and indexes, entry points, manifests, relevant source modules, tests, CI, configuration examples, and deployment files. For a large project, map modules first and inspect the evidence needed for each documented topic; do not assume a small sample proves complete coverage.
- Build a working map of relevant audiences, topics, existing pages, missing information, and source evidence. Use it to guide the work; an extra inventory document is not required.
- Distinguish observed implementation, explicitly confirmed but unimplemented requirements, and unknown or conflicting information. Code alone does not establish product intent. Do not invent requirements, architecture, commands, supported platforms, or operational guarantees.
- Use read-only inspection to establish the baseline. Do not run deployment commands, migrations, or an entire test suite merely to initialize docs. Document test commands found in the project and distinguish available tests from tests actually executed. Do not copy credentials, private transcripts, or secret configuration values.

## Maintain Necessary Knowledge

- Cover the needs that actually apply: product scope and business rules; user operations and limits; installation and configuration; architecture, interfaces and data; development and testing; deployment, upgrades, rollback, monitoring and troubleshooting.
- Choose focused documents according to the project and readers. Do not force a fixed number of pages, create irrelevant categories, or make an empty page for every audience. Keep each fact in one place and link to it from other topics.
- Reuse valid existing pages. Update current reference pages to describe current behavior, remove obsolete statements where the replacement is established, merge duplicates, and repair conflicting references. Preserve useful rationale and history separately when needed. Do not overwrite existing files wholesale or delete material whose validity is uncertain.
- Put new project documentation under docs/. Preserve useful existing paths where practical; when moving a page is necessary, update its links and indexes. Keep docs/index.md linked to category indexes and category indexes linked to focused pages. Add or repair the link to docs/index.md in AGENTS.md for Codex or DeepSeek Harness, or CLAUDE.md for Claude Code, preserving all unrelated instructions.
- Follow the requested language or the existing documentation language. If neither establishes a language, follow the user's language. When bilingual output is requested, provide corresponding Chinese and English pages with language links, matching facts and examples. Do not automatically translate an entire monolingual project.
- Keep unverified facts explicitly labeled and local to the relevant topic. Ask only about information that is essential and cannot be established from the project; continue independent documentation work while it is unresolved.

## Verify And Finish

- Check relative links, indexes, referenced paths, documented commands against their definitions, requirement status, and consistency across pages. Do not describe available test scripts as passing tests without execution evidence.
- Review the diff to confirm only the requested documentation and agent entry changed. Repeated initialization should fill remaining gaps and reconcile actual changes without producing duplicate pages or rewriting unchanged information.
- Report the documentation entry, significant coverage, checks performed, and any unresolved facts. Initialization is complete when necessary documentation reflects the inspected project within the requested scope and its indexes work. Do not claim the entire product or implementation is complete merely because documentation is initialized. Follow active Stop-audit requirements without inventing a new completion protocol.

## 中文使用要点

用户请求初始化老项目文档时，先核对代码、配置、测试和已有文档，再补齐实际需要的知识；不要只生成空模板，也不要修改业务代码来迎合文档。

区分当前实现、已确认但未实现的需求和未知信息。按使用者、产品、研发、测试、运维和部署人员的实际需要组织内容，复用有效文档，修正过时说明与索引，避免重复和流水账。保留无法确认的内容并标明疑点，不凭空推断需求或宣称测试通过。

默认沿用项目文档语言；用户要求中英双语时提供事实一致、可互相切换的对应页面。重复执行只补缺和更新。Plan Mode 或写入受限时只给文档规划与待办，不宣称已经生成。
