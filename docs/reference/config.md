% Copyright 2026 Remy Blank <remy@c-space.org>
% SPDX-License-Identifier: MIT

# Configuration

```{role} py(code)
:language: python
```

## Document metadata

````{rst:directive} {metadata} [format]
This directive sets document metadata at the page level. The content of the
directive is parsed into a Python {py:class}`dict` and merged into the document
metadata. The following `format` values are supported:

- `json`: The content is a [JSON5](https://spec.json5.org/) object (without
  enclosing `{}`).
- `yaml` (default): The content is a [YAML](https://yaml.org/) document.

The {confval}`metadata` `conf.py` option defines site-wide default document
metadata.

{.rubric}
Options

```{rst:directive:option} recursive
When set, the metadata applies to the page descendants (as per the hierarchy
defined by {rst:dir}`toctree` directives) in addition to the page itself.
```
````

### Metadata fields

In addition to Sphinx-specific
[metadata fields](https://www.sphinx-doc.org/en/master/usage/restructuredtext/field-lists.html#special-metadata-fields),
t-doc uses the following document metadata fields for per-page configuration.

- `chartjs`: A map of config defaults for {rst:dir}`chartjs` charts.

- `date`: The date to use in headers and footers when printing. Defaults to the
  current date.

- `exec`: A map of per-language configuration for client-side
  [code execution](exec.md).

  ```{code-block} yaml
  exec:
    python:
      packages: [numpy]
  ```

- `hide`: A set of [elements to hide](layout.md#hide-elements) on the page.

- `jsxgraph`: A map of config defaults for {rst:dir}`jsxgraph` graphs.

- `mathjax`: A map of
  [MathJax configuration](https://docs.mathjax.org/en/stable/web/configuration.html)
  overrides.

  - `output`: The default output processor (`chtml`, `svg`). The default is
    `svg`.

- `mermaid`: A map of config properties for {rst:dir}`mermaid` diagrams.

- `page-break-avoid-inside`: A level or list of levels of sections inside which
  page breaks should be avoided.

- `page-break-force`: A level or list of levels of sections before which a page
  break should be forced.

- `points`: Defines how [point](layout.md#points) values are formatted.

- `print-styles`: A CSS stylesheet URL to use when printing. Relative URLs are
  resolved relative to the `_static` directory. The following print stylesheets
  are provided:

  - `tdoc/print.css`
    - Header, left: The value of the `subject` metadata.
    - Header, right: The first-level title of the document.
    - Footer, left: The site author.
    - Footer, center: The page number and the total number of pages.
    - Footer, right: The value of the `date` metadata.
  - `tdoc/print-exam.css`
    - Header, left: The value of the `subject` metadata.
    - Header, center: The first-level title of the document.
    - Header, right: The value of the `date` metadata.
    - Footer, left: The site author.
    - Footer, center: The page number and the total number of pages.

- `scripts`: A list of scripts to reference from the page header through
  `<script>`{l=html} elements. The list items can be either strings (the URL of
  the script) or maps. For maps, the `src` key specifies the URL of the script,
  and other keys are added to the `<script>`{l=html} element. Relative URLs are
  resolved relative to the `_static` directory.

  ```{code-block} yaml
  scripts:
    - classic-script.js
    - src: module-script.js
      type: module
    - https://code.jquery.com/jquery-3.7.1.min.js
  ```

- `solutions`: Controls how [solutions](elements.md#solution) are displayed.

- `styles`: A list of CSS stylesheets to reference from the page header through
  `<link>`{l=html} elements. The list items can be either strings (the URL of
  the stylesheet) or maps. For maps, the `src` key specifies the URL of the
  stylesheet, and other keys are added to the `<link>`{l=html} element. Relative
  URLs are resolved relative to the `_static` directory.

  ```{code-block} yaml
  styles:
    - custom-styles.css
    - src: print-styles.css
      media: print
    - https://example.com/styles.css
  ```

- `subject`: The subject covered by the document. This may be used by print
  stylesheets in headers or footers.

- `versions`: A map overriding the versions of JavaScript dependencies on a
  page. The keys are dependency identifiers and the values can be either version
  numbers or full URLs. See
  [`deps.py`](https://github.com/t-doc-org/common/blob/main/tdoc/common/deps.py)
  for the list of dependencies and their default version.

  ```{code-block} yaml
  versions:
    polyscript: 0.17.30
    pyodide: https://cdn.jsdelivr.net/pyodide/v0.27.7/full
  ```

## Default directive options

`````{rst:directive} {defaults} directive
This directive sets default options for a directive type for the current
document, starting from the current location. All directives of the given type
that follow the {rst:dir}`defaults` block take their default option values from
that block. Options from the directive itself override the default.

A document can contain multiple {rst:dir}`defaults` blocks for the same
directive type. Each occurrence replaces the previous one, i.e. they don't
combine.

The {confval}`tdoc_directive_defaults` `conf.py` option defines site-wide
directive option defaults. Moreover, the defaults for the following directives
are changed globally (but they can still be overridden).

- {rst:dir}`{toctree} :maxdepth: <toctree>` defaults to `1` instead of `-1`.

````{code-block}
```{exec} python
# Uses the directive's default options
```

```{defaults} exec
:when: load
:class: hidden
```

```{exec} python
# Uses ':when: load' and ':class: hidden'
```

```{exec} python
:when: click
# Uses ':when: click' and ':class: hidden'
```

```{defaults} exec
:when: click
```

```{exec} python
# Uses ':when: click' and no :class:
```
````
`````

## Sphinx configuration

The Sphinx configuration is located in the file `docs/conf.py`. The options that
aren't specific to t-doc are described in the Sphinx documentation
([configuration](https://www.sphinx-doc.org/en/master/usage/configuration.html),
[extensions](https://www.sphinx-doc.org/en/master/usage/extensions/index.html)).
t-doc defines additional options described below.

t-doc provides defaults for many options in the
[`tdoc.common.defaults`](https://github.com/t-doc-org/common/blob/main/tdoc/common/defaults.py)
module, which is intended to be wildcard-imported into `conf.py`.

```{code-block} python
from tdoc.common.defaults import *
```

```{confval} license
:type: {py}`str`
:default: {py}`""`
The license under which the site content is distributed.
```

```{confval} license_url
:type: {py}`str`
:default: Set automatically for some licenses, {py}`""` otherwise.
The URL of a page showing the full content of the license under which the site
content is distributed.
```

```{confval} metadata
:type: {py}`dict`
:default: {py}`{}`
Site-wide default document metadata.
```

```{confval} tdoc
:type: {py}`dict`
:default: {py}`{}`
A {py:class}`dict` that is converted to JSON and made available to JavaScript
as `tdoc.conf`.
```

```{confval} tdoc_api
:type: {py}`str`
:default: {py}`"api"`
The hostname below {confval}`tdoc_domain` at which the API is served. The base
URL of the API is `https://{tdoc_api}.{domain}`.
```

```{confval} tdoc_directive_defaults
:type: {py}`dict`
:default: {py}`{}`
Site-wide defaults for directive options. Each entry maps a directive name to a
{py:class}`dict` containing default option values for that directive.
```

```{confval} tdoc_domain
:type: {py}`str`
:default: {py}`"t-doc.org"`
The apex domain below which sites are deployed.
```

```{confval} tdoc_domain_storage
:type: {py}`str`
:default: {py}`{}`
t-doc sites are deployed as sub-domains (e.g. `common.t-doc.org`) of an apex
domain (e.g. `t-doc.org`). The apex site provides access to a subset of its
`localStorage` to sub-domains. This option configures the domain-wide storage;
the following keys can be set:

- `allowed_origins`: A regexp matching origins that are allowed to read and
  write to domain-wide storage. This option must be set on the apex site.
- `allowed_keys`: The storage keys that can be read and written. This option
  must be set on the apex site.

See the
[configuration for `t-doc.org`](https://github.com/t-doc-org/t-doc-org.github.io/blob/main/docs/conf.py)
for an example.
```

```{confval} tdoc_enable_sab
:type: {py}`str`, one of `no`, `cross-origin-isolation`, `sabayon`
:default: {py}`"no"`
The strategy to use to work around the absence of `SharedArrayBuffer`.
- `no`: Don't set up a workaround.
- `cross-origin-isolation`: Install a service worker that adds cross-origin
  isolation headers.
- `sabayon`: Install a service worker running
  [Sabayon](https://github.com/WebReflection/sabayon).
```

```{confval} tdoc_repos
:type: {py}`str`
:default: {py}`"https://rc.{tdoc_domain}/"`
The base URL of the site repositories.
```

```{confval} tdoc_source_type
:type: {py}`str`, one of `md`, `rst`
:default: {py}`"md"`
The style to use when documenting roles and directives.
- `markdown`: Use Markdown style, i.e. `{role}` and `{directive}`.
- `rst`: Use reStructuredText style, i.e. `:role:` and `.. directive::`.
```

## CLI and API configuration

The `tdoc` CLI and the API server read their configuration from the following
[TOML](https://toml.io/en/) files (if present). Their content is merged, with
settings from later files overriding earlier ones.

- [`config/tdoc.toml`](https://github.com/t-doc-org/common/blob/main/config/tdoc.toml)
  from the [`common`](https://github.com/t-doc-org/common) repository. The
  `common` site uses its own copy; for other sites, it is fetched by the
  `run.py` script.
- `tdoc.toml` (versioned) at the root of the site repository.
- `tdoc.local.toml` (unversioned) at the root of the site repository.

The location of the site repository is determined by starting from the current
directory, looking for files named `run.py` and `docs/conf.py`, and moving up
the hierarchy until they are found. The location can also be specified
explicitly with the `--site-repo` option or the `TDOC_SITE_REPO` environment
variable.

If not specified otherwise, configuration values that represent paths **resolve
relative paths from the root of the site repository**.

### `[client]`

This table configures options related to client-side functionality.

- `config_cache_size` (default: `1024`): The maximum number of entries in the
  client config LRU cache.

### `[[client.configs.*]]`

These tables configure the values of client configs depending on request
attributes. The list name (the part after the last `.`) corresponds to the
config name. When computing configs, the tables in the list are matched in order
against request attributes. The first matching table determines the value of the
config. For a table to match, all the specified conditions must be fulfilled:

- The `local` condition must match.
- The `version.*` conditions must all match.
- For `origin*`, `client*` and `user*` conditions, the corresponding attribute
  must match either the list or the fraction condition.

The following table keys can be set:

- `value`: The value of the config if the attributes match.
- `local`: When set, match only when running on a local server (`true`) or a
  deployment server (`false`).
- `version`: When set, match only when the client version matches all the
  specified conditions. The value is a table with keys `lt`, `le`, `gt`, `ge`,
  `eq` and `ne` (for `<`, `<=`, `>`, `>=`, `==` and `!=`, respectively), and
  version strings as values (e.g. `"1.2"`).
- `origins`: A list of origins that match.
- `origin_fraction`: The fraction of origins that match.
- `clients`: A list of client IDs that match.
- `client_fraction`: The fraction of client IDs that match.
- `users`: A list of user IDs that match.
- `user_fraction`: The fraction of user IDs that match. Anonymous users never
  match.

`*_fraction` options operate on a hash that maps the corresponding request
attribute to the interval $[0; 1[$. The options can be set to one of the
following values:

- A number `a`: the attribute matches if its hash is in the interval $[0, a[$.
- A 2-number list `[a, b]`: the attribute matches if its hash is in the interval
  $[a, b[$.

Clients cache their config in local storage. They read the cached config once on
page load, then update the cached config once and hourly after that. So config
changes only apply on the next page load.

#### `[[client.configs.reload]]`

This client config allows forcing page reloads for specific clients. If this
value is set when fetching client configs, and it differs from the previous
value (or if it wasn't set before), the page reloads.

### `[deployment]`

This table configures a multi-site t-doc deployment.

- `access_control_max_age`: The value to use for the
  [`Access-Control-Max-Age`](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Access-Control-Max-Age)
  header. If the key isn't defined, the header isn't sent.
- `aio_threads`: The maximum number of worker threads to use for running
  blocking code from asynchronous IO code.
- `domain`: The apex domain of the deployment. The API server allows
  cross-origin requests from this domain and all direct subdomains.
- `scheme` (default: `"https"`): The scheme over which the deployment is served.

### `[deployment.websocket]`

This table configures the websocket server of the API.

- `host`: The network interfaces to bind the server to.
- `path`: The path to the Unix socket to bind the server to. When set, `host`
  and `port` are ignored.
- `permissions` (default: `0o600`): The permissions to set on the Unix socket.
- `port` (default: `0`): The TCP port to listen on. When zero, choose a random
  port.

### `[import-files]`

This table defines files to be copied from outside the repository. The files are
copied by the local server whenever they change. This allows keeping sets of
files in sync between repositories, while keeping the repositories hermetic.

The keys of the `[import-files]` table determine the destination directory below
`docs/_import` into which the files are copied (using the same hierarchy as the
source), and the values define the source files.

- Table values use the following keys:
  - `src`: The path to the directory containing the source files. Relative paths
    are interpreted relative to the directory containing the config file.
  - `include`: An array of
    [glob patterns](https://docs.python.org/3/library/pathlib.html#pattern-language)
    matching paths relative to `src` of files to include in the import.
  - `exclude`: An array of
    [glob patterns](https://docs.python.org/3/library/pathlib.html#pattern-language)
    matching paths relative to `src` of files to exclude from the import. If a
    file matches both `include` and `exclude`, then it isn't imported.

- String values are a shortcut for:

  ```{code-block} toml
  KEY = {src = "VALUE", include = ["**/*.export/**', '**/*.export.*"], exclude = ["_import/**"]}
  ```

**Example:**

```{code-block} toml
:caption: `site1/tdoc.local.toml`
[import-files]
site2 = "../site2/docs"
```

### `[logging]`

This table configures the logging subsystem.

- `format` (default:
  [`default_query_format`](https://github.com/t-doc-org/common/blob/main/tdoc/common/logs.py)):
  The [format string](#log-format-strings) to use for log query output.
- `level` (default: `"NOTSET"`): The overall
  [log level](https://docs.python.org/3/library/logging.html#logging-levels).
- `transport` (default: `"queue"`): Either `"queue"` to run the log handlers in
  a separate thread and passing log records via a queue, or `"none"` to run the
  log handlers in-line with the log statements.

### `[[logging.databases]]`

These tables define logging handlers that store records in a SQLite database.

- [Common database options](#common-database-options)
- `enabled` (default: `true`): Enables or disables the handler.
- `level` (default: `"NOTSET"`): The
  [log level](https://docs.python.org/3/library/logging.html#logging-levels)
  for this handler.
- `flush_interval` (default: `5`): The interval in seconds at which queued log
  records are flushed to the database.
- `purge_interval` (default: `"1h"`): The interval at which stored log records
  that are out of retention are removed from the database.
- `retain` (default: `"90d"`): The stored log record retention. Log records that
  are older than the retention are remove from the database.

### `[[logging.files]]`

These tables define logging handlers that store records in text files.

- `compress` (default: `true`): When `true`, compress log files after rotation.
- `enabled` (default: `true`): Enables or disables the handler.
- `format` (default:
  [`default_file_format`](https://github.com/t-doc-org/common/blob/main/tdoc/common/logs.py)):
  The [format string](#log-format-strings) to use for writing to the file.
- `level` (default: `"NOTSET"`): The
  [log level](https://docs.python.org/3/library/logging.html#logging-levels)
  for this handler.
- `path`: The path to the log file.
- `permissions` (default: `0o600`): The permissions to set on log files.
- `rotate`: The log file
  {py:class}`rotation parameters <logging.handlers.TimedRotatingFileHandler>`,
  as a table with the following keys:
  - `when` (default: `"W6"`): The type of rotation interval.
  - `interval` (default: `1`): The number of intervals after which to rotate the
    log file.
  - `keep` (default: `4`): The number of rotated files to keep.

### `[logging.loggers]`

This table configures individual loggers. The keys are logger names, and the
values are tables that can contain the following keys.

- `level`: The
  [log level](https://docs.python.org/3/library/logging.html#logging-levels)
  for the logger. Use the value `"DISABLED"` to disable logging for this logger.

### `[logging.stream]`

This table configures the logging handler that outputs log records to `stderr`.

- `enabled` (default: `true`): Enables or disables the handler.
- `format` (default:
  [`default_stream_format`](https://github.com/t-doc-org/common/blob/main/tdoc/common/logs.py)):
  The [format string](#log-format-strings) to use for output.
- `level` (default: `"NOTSET"`): The
  [log level](https://docs.python.org/3/library/logging.html#logging-levels)
  for this handler.

### `[[oidc.issuers]]`

These tables configure [OIDC](https://openid.net/developers/how-connect-works/)
issuers.

- `enabled` (default: `true`): Enables or disables an issuer.
- `client_id`: The client ID to use when communicating with the issuer.
- `client_secret`: The client secret to use when communicating with the issuer.
- `create_users`: An array of spec tables that define how to auto-create t-doc
  users from OIDC tokens. When an unknown user tries to log in, their OIDC token
  is matched against the claims in this array. The first matching entry causes
  a new t-doc user to be created. If no entries match, the login is rejected.
  - `claims`: A table whose keys specify OIDC token keys, and values specify the
    allowed token values. String values are regexps matched against the token
    value. Other value types are compared for equality.
  - `username`: The key of the OIDC token whose value should be used as the new
    user's username.
- `issuer`: The issuer URI.
- `label`: The label to use for the issuer in the login dialog.

The following example defines a Google issuer, with automatic user creation for
users in the `example.com` domain whose email was verified, using their email
address as a username.

```{code-block} toml
[[oidc.issuers]]
label = "Google"
issuer = "https://accounts.google.com"
client_id = "123456789012-a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6.apps.googleusercontent.com"
client_secret = "GOCSPX-0123456789abcdefghijklmnopqr"
create_users = [
   {claims = {hd = 'example\.com', email_verified = true}, username = "email"},
]
```

### `[oidc.token]`

This table configures options related to
[JSON Web Tokens](https://openid.net/developers/how-connect-works/) (JWT).

- `algorithms` (default: `["RS256"]`): The set of JWT signature algorithms to
  accept.
- `verify_leeway_secs` (default: `60`): The maximum clock skew in seconds to
  accept when verifying JWTs.

### `[python]`

This table configures options related to the Python interpreter.

- `minimum`: The minimum Python version that can be used. The CLI and API refuse
  to start if the Python version is lower than this.
- `recommend`: The recommended Python version. If the Python version is lower
  than this, the local server displays an info or warning message suggesting an
  upgrade.

### `[repo]`

This table configures options related to repository access.

- `bcrypt_rounds` (default: `10`): The number of rounds to use when encrypting
  generated repository passwords with bcrypt.

### `[run]`

This table configures options related to the `run.py` script.

- `hermetic`: When `true`, install the exact versions specified by the versioned
  [requirements files](https://github.com/t-doc-org/common/blob/main/config/requirements).
  When `false`, only specify the version of the package itself, but not of its
  dependencies.
- `package`: The name of the Python package to use.
- `version`: The version of the Python package to use, either a version, or a
  name listed in the `[run.versions]` table, or `"dev"` to use an editable
  package (only relevant for the `common` repository).

### `[run.defaults]`

This table defines the default commands and arguments that `run.py` should use
when no command and arguments are provided.

- `command`: The default command and arguments to use when `version` isn't
  `"dev"`.
- `command_*`: Additional arguments to append to `command`. The values are
  appended in key order.
- `command-dev`: The default command and arguments to use when `version` is
  `"dev"`.
- `command-dev_*`: Additional arguments to append to `command-dev`. The values
  are appended in key order.

### `[run.versions]`

This table defines names that can be used in `run.version`, typically to define
release tracks. The keys are the names, and the values are the version
corresponding to the name.

### `[site]`

This table configures options related to site repositories.

- `trusted` (default: `false`): When `true`, the site repository is trusted.
  Untrusted sites can only be built via their own `run.py` script; building
  via a local clone of the `common` repository
  ([development workflow](/manual/development.md#run)) must be done in a
  sandbox.

### `[store]`

This table configures the database that stores site and user data.

- [Common database options](#common-database-options)
- `poll_interval` (default: `1`): The interval in seconds at which to poll the
  database for cross-process notifications.

### `[test.site]`

This table configures options related to testing site repositories.

- `sandboxed` (default: `[]`): The default list of repositories for the
  `tdoc test site` command, when it is run inside a sandbox.
- `trusted` (default: `[]`): A list of site repositories that are trusted, and
  can be tested outside of a sandbox. This is also used as the default list of
  repositories for the `tdoc test site` command, when it is run outside of a
  sandbox.

### Common database options

- `cached_statements` (default: `128`): The number of SQL statements that should
  be cached.
- `path`: The path to the database file.
- `pragma`: A table of pragmas to set on database connections.
- `read.affinity_pools` (default: `64`): The number of separate pools for
  connections with affinity.
- `read.cache` (default: `"private"`): The type of cache to use for read
  connections; one of `"private"` or `"shared"`.
- `timeout` (default: `5`): The timeout in seconds for waiting for a locked
  database.
- `write.isolation_level` (default: `"immediate"`): The transaction behavior;
  one of `"deferred"`, `"exclusive"` or `"immediate"`.

### Log format strings

Log format strings are `{}`-based
[format strings](https://docs.python.org/3/library/string.html#formatstrings)
that determine how log records should be formatted. The following attributes are
available within the format string:

- The [`LogRecord` attributes](https://docs.python.org/3/library/logging.html#logrecord-attributes).
- `ctx`: A string representing the context where the log record was created.
  This is the thread name by default, but it can be set explicitly e.g. to a
  request identifier.
- `ctxc`: An ANSI sequence setting a color based on the value of `ctx`.
- `levelc`: A color value appropriate for the
  [log level](https://docs.python.org/3/library/logging.html#logging-levels).
- `leveli`: The first letter of the
  [log level](https://docs.python.org/3/library/logging.html#logging-levels)
  name.
- The [ANSI escape sequences](https://en.wikipedia.org/wiki/ANSI_escape_code)
  defined in
  [`ansi_seqs`](https://github.com/t-doc-org/common/blob/main/tdoc/common/console.py).
