% Copyright 2024 Remy Blank <remy@c-space.org>
% SPDX-License-Identifier: MIT

# Release notes

(release-1-3)=
## 1.3 *(2027-01-02)*

- Added [impersonation](/manual/use.md#impersonation) functionality.
- Added author information to the editor history viewer.
- Fixed the network errors that could occur when reloading multiple pages
  against a local server on Windows.
- [Full changelog](https://github.com/t-doc-org/common/compare/1.2...1.3)

(release-1-2)=
## 1.2 *(2026-12-17)*

- Added a menu to {rst:dir}`exec` blocks, for less-frequently used or
  potentially destructive functionality.
- Added a history viewer to cloud-stored editors.
- Added an option to disable the local storage fallback for cloud-stored
  editors.
- Removed the `{exec} :reset:` option. The reset functionality is now in the
  menu, and has a confirmation prompt that explains how to get the previous
  content back. This should be safe enough.
- [Full changelog](https://github.com/t-doc-org/common/compare/1.1...1.2)

(release-1-1)=
## 1.1 *(2026-11-26)*

- Fixed hangs of the local server when navigating pages quickly.
- Reduced the resource usage of observables.
- [Full changelog](https://github.com/t-doc-org/common/compare/1.0...1.1)

(release-1-0)=
## 1.0 *(2026-11-19)*

- After 2029 changesets and 99 releases over 2 years and 4 months, and growing
  use by hundreds of students, **it's time to call this a major stable
  release**. (Also, it makes it easier to count releases.)
  - A huge thank you to my partner-in-crime &#x2764;&#xfe0f; for all the great
    ideas and discussions, as well as to our early adopters for their feedback
    and patience. This wouldn't have been possible without y'all.
- Added expansion of role references in Xournal++ files rendered by
  {rst:role}`xopp` roles.
- Hid {rst:dir}`quiz` and {rst:dir}`exec` controls when printing.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.99...1.0)

(release-0-99)=
## 0.99 *(2026-11-11)*

- Reimplemented most API endpoints as RPCs over websockets.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.98...0.99)

(release-0-98)=
## 0.98 *(2026-11-01)*

- Improved {rst:dir}`flex-table` to accept classes as directive arguments.
- Improved {rst:dir}`list-grid` for simple cases by accepting column definitions
  as directive arguments.
- Fixed the position of list markers when list items start with certain kinds of
  block content.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.97...0.98)

(release-0-97)=
## 0.97 *(2026-10-22)*

- Updated packages affected by the
  [eMudhra fiasco](https://en.wikipedia.org/wiki/EMudhra#2026_intermediate_certificate_compromise).
- Fixed the vertical alignment of quiz checkboxes and radio buttons when using
  images rendered from Python as answers.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.96...0.97)

(release-0-96)=
## 0.96 *(2026-10-01)*

- Fixed the incoming changes and unknown files checks.
- Fixed a spurious `PermissionError` when building on Windows.
- Added a `/metrics` API endpoint and added some useful metrics.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.95...0.96)

(release-0-95)=
## 0.95 *(2026-09-15)*

- Fixed an issue in the detection of duplicate {rst:dir}`exec` editor IDs.
- Fixed an issue in the computation of remote changes.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.94...0.95)

(release-0-94)=
## 0.94 *(2026-09-13)*

- Enabled foreign key constraint enforcement in {rst:dir}`{exec} sql <exec>`
  blocks.
- Changed non-editable {rst:dir}`exec` blocks to display code with a read-only
  editor.
- Fixed the layout of quizzes with {rst:dir}`exec` blocks and right-aligned
  fields.
- Moved the repository status reporting from the left sidebar to build messages.
- Added a notification about Python upgrades.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.93...0.94)

(release-0-93)=
## 0.93 *(2026-09-07)*

- Added build status information to the site when serving locally.
- Added [fixes](/fixes.md), a notification channel for actions that need to be
  performed by site owners.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.92...0.93)

(release-0-92)=
## 0.92 *(2026-08-29)*

- Indicate the presence of unknown files in the repository status panel when
  serving locally.
- Parallelized the rendering of {rst:role}`xopp` targets.
- Fixed an issue with the {rst:role}`xopp` role during incremental builds.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.91...0.92)

(release-0-91)=
## 0.91 *(2026-08-27)*

- Added cloud-based editor storage for logged-in users.
- Added the {rst:role}`xopp` role to integrate Xournal++ documents.
- Added a build status indicator in the navbar when serving locally.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.90...0.91)

(release-0-90)=
## 0.90 *(2026-08-13)*

- Fixed the {rst:role}`num1` and {rst:role}`num2` roles to use the page
  hierarchy instead of file names to determine when to reset the numbering, and
  added {rst:role}`num3`.
- Made {rst:dir}`{exec} :when: <exec:when>` more flexible by changing it to a
  set of triggers.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.89...0.90)

(release-0-89)=
## 0.89 *(2026-08-11)*

- Downgraded JSXGraph. The bug introduced in the previous release was fixed but
  not released yet; until then, we'll use the older version.
- Fixed the monospace font to avoid programming ligatures.
- Fixed the layout of {rst:dir}`exec` blocks within {rst:dir}`quiz-check`
  groups.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.88...0.89)

(release-0-88)=
## 0.88 *(2026-08-04)*

- Updated Pyodide. The default Python version is now 3.14.2, and `pygame-ce` is
  supported again.
- Updated JSXGraph. Note that **this version has a
  [bug](https://github.com/jsxgraph/jsxgraph/issues/824) where function graphs
  with very large values (e.g. $\tan(x)$) may fail to render**; use
  {js:func}`math.clip` to limit the function value to work around the issue.
- Updated sphinx-book-theme and pydata-sphinx-theme. This may cause some minor
  visual differences.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.87...0.88)

(release-0-87)=
## 0.87 *(2026-07-31)*

- Added the {rst:dir}`quiz-check` directive for multiple-choice quiz questions.
- Improved the layout of lists with multiple paragraphs or nested lists.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.86...0.87)

(release-0-86)=
## 0.86 *(2026-07-25)*

- Added
  [permission-based styling](/reference/layout.md#permission-based-styling).
- Added the [display of coordinates](/reference/exec.md#image-coordinates) in
  rendered images and canvases.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.85...0.86)

(release-0-85)=
## 0.85 *(2026-07-20)*

- Changed the default for {rst:dir}`{toctree} :maxdepth: <toctree>` to `1`.
- Fixed the vertical positioning of end-of-line leaders.
- Fixed MathJax rendering issues for some symbols, and added support for all
  fonts.
- Added CLI sub-commands to simplify the creation of new sites.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.84...0.85)

(release-0-84)=
## 0.84 *(2026-07-15)*

- Added the {rst:dir}`{metadata} :recursive: <metadata:recursive>` option to
  enable page metadata inheritance.
- Added the {confval}`tdoc_directive_defaults` configuration value.
- Moved the environment name from the {rst:dir}`exec` argument list to an
  {rst:dir}`:env: <exec:env>` option, so that it can be set for whole pages with the
  {rst:dir}`defaults` directive.
- Changed the default for `{exec} :reset:` to `hide`. The button is too
  dangerous to be this close to the "Run" button in general.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.83...0.84)

(release-0-83)=
## 0.83 *(2026-07-05)*

- Changed the documentation of roles and directives to use Markdown syntax.
- Fixed an issue with local user info caching.
- Updated all dependencies.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.82...0.83)

(release-0-82)=
## 0.82 *(2026-07-01)*

- Added dynamic annotation functionality to the `chart` {rst:dir}`chartjs`
  renderer.
- Added the `venn` {rst:dir}`chartjs` renderer.
- Added a mechanism to register and use {rst:dir}`chartjs` plugins, and added
  the `background` plugin.
- Improved MathJax rendering performance by disabling accessibility options by
  default (they can still be enabled by the user in the menu).
- Changed the authentication to be cookie-based instead of storing the token
  in local storage.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.81...0.82)

(release-0-81)=
## 0.81 *(2026-06-25)*

- Added extension points to allow augmenting t-doc functionality from site
  repositories.
- Added support for `sys.excepthook`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.80...0.81)

(release-0-80)=
## 0.80 *(2026-06-15)*

- Fixed the rendering of {rst:dir}`exec` output.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.79...0.80)

(release-0-79)=
## 0.79 *(2026-06-14)*

- Added the `density-function` template for {rst:dir}`chartjs`.
- Made the `cumulative-distribution-function` templates for {rst:dir}`chartjs`
  and {rst:dir}`jsxgraph` piecewise linear when based on a distribution.
- Improved error reporting for {rst:dir}`jsxgraph` and {rst:dir}`chartjs`
  directives.
- **This release breaks the rendering of {rst:dir}`exec` output.**
- [Full changelog](https://github.com/t-doc-org/common/compare/0.78...0.79)

(release-0-78)=
## 0.78 *(2026-06-10)*

- Added reporting of available remote changes when serving locally.
- Added a mechanism to inhibit forced page breaks due to `page-break-force`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.77...0.78)

(release-0-77)=
## 0.77 *(2026-06-07)*

- Added styling for framed containers.
- Set a default print stylesheet.
- Fixed rendering issues with {rst:dir}`chartjs` directives when resizing and
  printing.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.76...0.77)

(release-0-76)=
## 0.76 *(2026-06-04)*

- Added more {rst:dir}`chartjs` chart types.
- Added annotation functionality to {rst:dir}`chartjs` charts.
- Added the `cumulative-distribution-function` templates for {rst:dir}`chartjs`
  and {rst:dir}`jsxgraph`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.75...0.76)

(release-0-75)=
## 0.75 *(2026-05-24)*

- Added merging of multiple configs in {rst:dir}`chartjs`.
- Added named attribute sets for {rst:dir}`chartjs` and {rst:dir}`jsxgraph`
  directives.
- Made template registration simpler and more flexible for {rst:dir}`chartjs`
  and {rst:dir}`jsxgraph` directives.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.74...0.75)

(release-0-74)=
## 0.74 *(2026-05-20)*

- Added the {rst:dir}`chartjs` directive.
- Improved dark theme support for {rst:dir}`jsxgraph`, {rst:dir}`mermaid` and
  {rst:dir}`graphviz` directives.
- Added support for JSON5 in {rst:dir}`metadata` directives.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.73...0.74)

(release-0-73)=
## 0.73 *(2026-05-14)*

- Added `tdoc` sub-commands to manage sandboxed shells for operating on
  untrusted site repositories.
- Migrated most of the scripts in `tools/` to `tdoc` sub-commands.
- Colorized log and test output.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.72...0.73)

(release-0-72)=
## 0.72 *(2026-04-19)*

- Added a [mechanism](/reference/config.md#import-files) to the local server to
  import out-of-repository files.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.71...0.72)

(release-0-71)=
## 0.71 *(2026-03-21)*

- Added the [`hide`](/reference/layout.md#hide-elements) {rst:dir}`metadata` to
  hide navigation elements (navbar, sidebars, footers) on individual pages.
- Added a visual indication to {rst:dir}`solution` blocks that are dynamically
  hidden.
- Made `solutions: dynamic` the default.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.70...0.71)

(release-0-70)=
## 0.70 *(2026-03-06)*

- Upgraded to
  [MathJax 4](https://docs.mathjax.org/en/latest/upgrading/whats-new-4.0.html).
  This can cause minor layout changes for `{math}` {rst:dir}`roles <math>` and
  {rst:role}`directives <math>` (and the corresponding `$` and `$$` shorthands),
  so it's a good idea to check math-heavy pages after the upgrade.
- Added support for status badges in the primary sidebar.
- Added support for more languages for custom {rst:dir}`exec` runners.
- Fixed images with relative URLs in [`{exec} html`](/reference/exec.md#html)
  blocks.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.69...0.70)

(release-0-69)=
## 0.69 *(2026-02-21)*

- Added the possibility to implmement custom {rst:dir}`exec` runners in site
  repositories.
- Fixed the OpenID Connect functionality to work with Microsoft as a provider.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.68...0.69)

(release-0-68)=
## 0.68 *(2026-01-18)*

- Added self-service management of repository access credentials.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.67...0.68)

(release-0-67)=
## 0.67 *(2026-01-04)*

- Fixed [`{exec} sql`](/reference/exec.md#sql).
- Added a logging subsystem to the API backend.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.66...0.67)

(release-0-66)=
## 0.66 *(2025-12-08)*

- Updated all dependencies.
- **This release breaks [`{exec} sql`](/reference/exec.md#sql)** due to a
  missing file in the default version of `@sqlite.org/sqlite-wasm`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.65...0.66)

(release-0-65)=
## 0.65 *(2025-12-08)*

- Added the page title to the navigation bar of
  [`{exec} html`](/reference/exec.md#html) blocks.
- Added console output to [`{exec} html`](/reference/exec.md#html) blocks.
- Fixed issues with relative links in [`{exec} html`](/reference/exec.md#html)
  blocks.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.64...0.65)

(release-0-64)=
## 0.64 *(2025-11-30)*

- Improved the rendering of axis tick labels in {rst:dir}`jsxgraph` directives.
- Added the `{exec} :reset:` option.
- Added login functionality based on
  [OpenID Connect](https://openid.net/developers/how-connect-works/).
- [Full changelog](https://github.com/t-doc-org/common/compare/0.63...0.64)

(release-0-63)=
## 0.63 *(2025-10-04)*

- Fixed layout issues in admonitions.
- Added a logo and a favicon. Yay!
- Split `run.py` into two stages, a loader (still in the site repository) and a
  payload fetched from GitHub. This should reduce the frequency of `run.py`
  updates across all repositories.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.62...0.63)

(release-0-62)=
## 0.62 *(2025-09-28)*

- Hardened t-doc against
  [supply chain attacks](https://en.wikipedia.org/wiki/Supply_chain_attack).
- [Full changelog](https://github.com/t-doc-org/common/compare/0.61...0.62)

(release-0-61)=
## 0.61 *(2025-09-14)*

- Added the {rst:role}`hspace` and {rst:role}`vspace` roles.
- Added the {rst:role}`leader` role.
- Added the `{jsxgraph} :template:` option.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.60...0.61)

(release-0-60)=
## 0.60 *(2025-09-07)*

- Added the {rst:role}`points` role.
- Added a print stylesheet for exams.
- Added support for styling console output with
  {rst:dir}`{exec} :console-style: <exec:console-style>`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.59...0.60)

(release-0-59)=
## 0.59 *(2025-08-23)*

- Added the {rst:dir}`mermaid` directive.
- Changed the mapping for auto-completion in editors from {kbd}`Enter` to
  {kbd}`Tab`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.58...0.59)

(release-0-58)=
## 0.58 *(2025-08-10)*

- Added the {rst:dir}`jsxgraph` directive.
- Made it easier to run multiple local servers simultaneously by automatically
  selecting a port.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.57...0.58)

(release-0-57)=
## 0.57 *(2025-08-05)*

- Added the {rst:dir}`list-grid` directive.
- Fixed {rst:dir}`exec` blocks with a `:caption:` option.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.56...0.57)

(release-0-56)=
## 0.56 *(2025-08-04)*

- Added the {rst:dir}`flex-table` directive.
- Added the {rst:dir}`block` and {rst:dir}`blocks` directives.
- Added the {rst:role}`num1`, {rst:role}`num2` and {rst:role}`nump` roles.
- Added styles for numbered lists and multi-column layouts.
- Added a print stylesheet and styles for column and page break control.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.55...0.56)

(release-0-55)=
## 0.55 *(2025-07-24)*

- &#x2764;&#xfe0f; **Happy anniversary t-doc!** &#x2764;&#xfe0f;\
  The first changeset was committed to the
  [`common`](https://github.com/t-doc-org/common) repository one year ago, on
  2024-07-23, followed by 682 more changesets until this release.
- Added support for running Python code on the main thread. This enables the use
  of `pygame-ce` in [`{exec} python`](/reference/exec.md#python) blocks.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.54...0.55)

(release-0-54)=
## 0.54 *(2025-07-10)*

- Fixed a build issue on Windows.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.53...0.54)

(release-0-53)=
## 0.53 *(2025-07-10)*

- Fixed an issue that broke [`{exec} python`](/reference/exec.md#python).
- **This release breaks builds on Windows.**
- [Full changelog](https://github.com/t-doc-org/common/compare/0.52...0.53)

(release-0-52)=
## 0.52 *(2025-07-10)*

- Unbundled most JavaScript dependencies. They are now loaded from a CDN, and
  cached locally when using the local server.
- **This release breaks [`{exec} python`](/reference/exec.md#python)
  directives.**
- [Full changelog](https://github.com/t-doc-org/common/compare/0.51...0.52)

(release-0-51)=
## 0.51 *(2025-06-28)*

- Added a UI for signing in and out. Signing in is domain-wide, so it needs to
  be done only once to work across all sites.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.50...0.51)

(release-0-50)=
## 0.50 *(2025-06-22)*

- Integrated table-based dynamic quizzes into the {rst:dir}`quiz` directive.
- Fixed an issue with line numbers in tracebacks in
  [`{exec} micropython`](/reference/exec.md#micropython).
- [Full changelog](https://github.com/t-doc-org/common/compare/0.49...0.50)

(release-0-49)=
## 0.49 *(2025-06-14)*

- Renamed "quizz" to "quiz" everywhere. English is hard.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.48...0.49)

(release-0-48)=
## 0.48 *(2025-06-13)*

- Added the {rst:dir}`quiz` directive and associated roles to create interactive
  quizzes.
- Reduced the latency of database change notifications, to make them practically
  instantaneous.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.47...0.48)

(release-0-47)=
## 0.47 *(2025-05-25)*

- Added the {rst:dir}`poll` directive to perform live audience polls.
- Improved the performance of incremental rebuilds.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.46...0.47)

(release-0-46)=
## 0.46 *(2025-05-20)*

- Fixed the rendering of {rst:role}`numref` references to {rst:role}`num` roles.
- Added automatic store upgrades.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.45...0.46)

(release-0-45)=
## 0.45 *(2025-05-17)*

- Made automatic rebuilds in the local server incremental. This significantly
  speeds up the edit-view loop.
- **This release breaks the rendering of {rst:role}`numref` references to
  {rst:role}`num` roles.** The links are correct, but their numbering is wrong.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.44...0.45)

(release-0-44)=
## 0.44 *(2025-05-16)*

- Added a config value to set the default solution visibility.
- Fixed an internal error in unauthenticated API requests.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.43...0.44)

(release-0-43)=
## 0.43 *(2025-05-15)*

- Added dynamic control of the visibility of solutions.
- Added support for user authentication.
- Added an event streaming API to enable more dynamic pages.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.42...0.43)

(release-0-42)=
## 0.42 *(2025-04-21)*

- Added a visual indication that editor content is unchanged.
- Added a mechanism to show removed solutions.
- Prepared for per-site subdomains.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.41...0.42)

(release-0-41)=
## 0.41 *(2025-04-13)*

- Added functionality to draw over page content.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.40...0.41)

(release-0-40)=
## 0.40 *(2025-04-11)*

- Added a metadata setting to remove the content of {rst:dir}`solution`
  directives from the output.
- Added an option to open the site in a browser when running the local server.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.39...0.40)

(release-0-39)=
## 0.39 *(2025-03-20)*

- Added table-based quiz generation functionality.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.38...0.39)

(release-0-38)=
## 0.38 *(2025-03-01)*

- Added a menu entry to read `main.py` in
  [`{exec} micropython`](/reference/exec.md#micropython).
- Simplified math typesetting in quiz prompts.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.37...0.38)

(release-0-37)=
## 0.37 *(2025-02-21)*

- Added support for programming MicroPython devices through
  [`{exec} micropython`](/reference/exec.md#micropython).
- [Full changelog](https://github.com/t-doc-org/common/compare/0.36...0.37)

(release-0-36)=
## 0.36 *(2025-02-13)*

- Improved command-line option parsing.
- Moved the check for upgrades to the `run.py` script.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.35...0.36)

(release-0-35)=
## 0.35 *(2025-02-06)*

- Simplified the generation of color output on the terminal.
- Refactored internals to enable running single-file scripts within the venv.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.34...0.35)

(release-0-34)=
## 0.34 *(2025-02-02)*

- Enabled loading packages for [`{exec} python`](/reference/exec.md#python)
  blocks.
  - Bundled the `micropip`, `packaging` and `sqlite3` packages.
- Enabled calling `async` functions synchronously on Chrome-based browsers.
- Added {py:func}`tdoc.core.input`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.33...0.34)

(release-0-33)=
## 0.33 *(2025-01-25)*

- Fixed the breakage in CLI sub-commands.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.32...0.33)

(release-0-32)=
## 0.32 *(2025-01-25)*

- Made it simpler to run a local server with a store.
- Added a script to test all document repositories.
- **This release breaks certain CLI sub-commands.**
- [Full changelog](https://github.com/t-doc-org/common/compare/0.31...0.32)

(release-0-31)=
## 0.31 *(2025-01-12)*

- Added the t-doc version in the content footer.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.30...0.31)

(release-0-30)=
## 0.30 *(2025-01-12)*

- Finalized the auto-install and upgrade functionality.
- On Windows, made the `run.py` script pause on termination due to an exception,
  so that the console window doesn't close immediately.
- Enabled development in an isolated virtual environment.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.29...0.30)

(release-0-29)=
## 0.29 *(2025-01-09)*

- Added a wrapper script for the `tdoc` command to auto-install and upgrade
  `t-doc-common`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.28...0.29)

(release-0-28)=
## 0.28 *(2025-01-09)*

- Fixed an issue with missing `_static` directories.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.27...0.28)

(release-0-27)=
## 0.27 *(2025-01-03)*

- Added packaging of Python modules in the `_python` directory.
- Added {py:func}`tdoc.core.redirect` to redirect `stdout` / `stderr`.
- Fixed the overflow of wide non-editable {rst:dir}`exec` blocks.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.26...0.27)

(release-0-26)=
## 0.26 *(2024-12-27)*

- Added quiz functionality.
- Fixed issues with non-ID characters in {rst:dir}`{exec} :after: <exec:after>`
  and {rst:dir}`{exec} :then: <exec:then>`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.25...0.26)

(release-0-25)=
## 0.25 *(2024-12-15)*

- Made editor IDs globally unique, to allow moving across documents.
- Made the "Toggle solutions" button conditional on the presence of solutions.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.24...0.25)

(release-0-24)=
## 0.24 *(2024-12-14)*

- Enabled saving the content of editors to browser local storage and restoring
  it on reload.
- Renamed `{exec} :editable:` to {rst:dir}`{exec} :editor: <exec:editor>`.
- Added links to the documentation of major dependencies.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.23...0.24)

(release-0-23)=
## 0.23 *(2024-12-07)*

- Converted the local server to WSGI.
- Added support for a backend store to the local server.
- Fixed more cosmetic issues with collapsed admonitions.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.22...0.23)

(release-0-22)=
## 0.22 *(2024-11-26)*

- Added some basic cryptographic helpers for secret management.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.21...0.22)

(release-0-21)=
## 0.21 *(2024-11-23)*

- Added the {rst:dir}`defaults` directive.
- Fixed a cosmetic issue with collapsed admonitions.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.20...0.21)

(release-0-20)=
## 0.20 *(2024-11-21)*

- Added the {rst:role}`num` role.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.19...0.20)

(release-0-19)=
## 0.19 *(2024-11-17)*

- Fixed the un-collapsing of admonitions through click events.
- Fixed the full-screen mode of [`{exec} html`](/reference/exec.md#html).
- [Full changelog](https://github.com/t-doc-org/common/compare/0.18...0.19)

(release-0-18)=
## 0.18 *(2024-11-14)*

- Added the {rst:dir}`youtube` and {rst:dir}`iframe` directives.
- Removed the dependency on `sphinx_togglebutton`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.17...0.18)

(release-0-17)=
## 0.17 *(2024-11-09)*

- Added the {rst:dir}`solution` directive and the "Toggle solutions" navbar
  button.
- Fixed the flickering on page load due to `sphinx_togglebutton`.
- Added an option to exclude files from watching in the local server.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.16...0.17)

(release-0-16)=
## 0.16 *(2024-11-03)*

- Added support for [`{exec} html`](/reference/exec.md#html).
- Added support for styling editors and output blocks with
  {rst:dir}`{exec} :style: <exec:style>` and
  {rst:dir}`{exec} :output-style: <exec:output-style>`.
- Added the {rst:dir}`metadata` directive.
- The rendered HTML output is now fully self-contained.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.15...0.16)

(release-0-15)=
## 0.15 *(2024-10-19)*

- Added a mechanism to render arbitrary HTML from
  [`{exec} python`](/reference/exec.md#python) blocks.
- Added a Python module to create SVG images.
- Added automatic focusing of [`{exec} python`](/reference/exec.md#python) text
  input elements.
- Fixed the positioning of the "Remove" button on scrollable tables.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.14...0.15)

(release-0-14)=
## 0.14 *(2024-10-03)*

- Added a button to remove {rst:dir}`{exec} <exec>` output.
- Fixed `{exec} :linenos:`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.13...0.14)

(release-0-13)=
## 0.13 *(2024-09-29)*

- Added support for executing blocks after a block with
  {rst:dir}`{exec} :then: <exec:then>`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.12...0.13)

(release-0-12)=
## 0.12 *(2024-09-28)*

- Added user input functionality for
  [`{exec} python`](/reference/exec.md#python) blocks.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.11...0.12)

(release-0-11)=
## 0.11 *(2024-09-27)*

- [`{exec} python`](/reference/exec.md#python) now works when offline.
- Fixed an issue that prevented entering the character `/` in editors.
- Disabled the search shortcut, as it can interfere with editors.
- Made the workaround for missing `SharedArrayBuffer` configurable.
  - By default, no workaround is installed, and Polyscript seems to work fine.
  - Cross-origin isolation can be enabled, but this breaks `<iframe>` tags.
  - Alternatively, a [Sabayon](https://github.com/WebReflection/sabayon) service
    worker can be installed.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.10...0.11)

(release-0-10)=
## 0.10 *(2024-09-21)*

- Added initial support for [`{exec} python`](/reference/exec.md#python).
  - Currently, Python code execution only works when online.
- Made the automatic page reloading more reactive.
- Made pages cross-origin isolated even if the server doesn't set the
  appropriate headers.
- **This release breaks `<iframe>` tags in documents.** On Chrome, setting the
  `credentialless` attribute on the `<iframe>` tags fixes the issue, but Firefox
  and Safari don't support it (yet).
- [Full changelog](https://github.com/t-doc-org/common/compare/0.9...0.10)

(release-0-9)=
## 0.9 *(2024-09-12)*

- Added automatic page reloading on successful builds in the local server.
- Fixed encoding issues with {rst:dir}`{exec} :include: <exec:include>`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.8...0.9)

(release-0-8)=
## 0.8 *(2024-09-12)*

- Allowed multiple references in {rst:dir}`{exec} :after: <exec:after>`.
- Added support for including external files with
  {rst:dir}`{exec} :include: <exec:include>`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.7...0.8)

(release-0-7)=
## 0.7 *(2024-09-07)*

- Fine-tuned the {rst:dir}`exec` control buttons.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.6...0.7)

(release-0-6)=
## 0.6 *(2024-09-07)*

- Added support for editable blocks with `{exec} :editable:`.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.5...0.6)

(release-0-5)=
## 0.5 *(2024-08-31)*

- Added on-click execution of {rst:dir}`exec` blocks.
- Added support for dependencies with {rst:dir}`{exec} :after: <exec:after>`.
- Added proper rendering of SQL errors in
  [`{exec} sql`](/reference/exec.md#sql).
- Fixed the handling of `NULL` values in [`{exec} sql`](/reference/exec.md#sql).
- [Full changelog](https://github.com/t-doc-org/common/compare/0.4...0.5)

(release-0-4)=
## 0.4 *(2024-08-22)*

- Added checking for updates in the local server.
- Added install, use and development documentation.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.3...0.4)

(release-0-3)=
## 0.3 *(2024-08-19)*

- Added automatic rebuilding on source file changes in the local server.
- [Full changelog](https://github.com/t-doc-org/common/compare/0.2...0.3)

(release-0-2)=
## 0.2 *(2024-08-17)*

- First public release.
- [Full changelog](https://github.com/t-doc-org/common/compare/8ae2347b49b91887c1482b3d5c7264aa56a985b0...0.2)

(release-0-1)=
## 0.1 *(2024-08-04)*

- Creation of the initial `pyproject.toml`.
- The version was set to 0.1, so there never actually was a 0.1 release.
- [Full changelog](https://github.com/t-doc-org/common/compare/f09cb32ebe453499cb75fbd492f74d0e7e12d544...8ae2347b49b91887c1482b3d5c7264aa56a985b0)

(release-0-0)=
## 0.0 *(2024-07-23)*

- Project creation.
- [Initial commit](https://github.com/t-doc-org/common/commit/f09cb32ebe453499cb75fbd492f74d0e7e12d544)
