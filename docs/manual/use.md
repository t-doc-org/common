% Copyright 2026 Remy Blank <remy@c-space.org>
% SPDX-License-Identifier: MIT

# Use sites

## Annotations

The pages of a site can be **annotated temporarily with hand drawings**. This is
useful e.g. while presenting to an audience.

- To **enable drawing**, click the "Draw" button (<i class="fa-pen tfa"></i>) in
  the navbar. A drawing toolbox appears in the navbar, and all interactions with
  the page content except scrolling are disabled.

  - <i class="fa-paintbrush tfa"></i> / <i class="fa-pencil tfa"></i> /
    <i class="fa-pen-ruler tfa"></i> / <i class="fa-arrow-right-long tfa"></i> /
    <i class="fa-square tfar"></i> / <i class="fa-circle tfar"></i> : Select
    the tool to use for drawing.
  - <i class="fa-eraser tfa"></i> : Toggle between drawing and erasing.
  - <i class="fa-trash tfa"></i> : Clear all annotations.
  - Slider: Select the stroke width.
  - <i class="fa-square tfa" style="color: #ff0000;"></i> /
    <i class="fa-square tfa" style="color: #008000;"></i> /
    <i class="fa-square tfa" style="color: #0000ff;"></i> /
    <i class="fa-square tfa" style="color: #00e0e0;"></i> /
    <i class="fa-square tfa" style="color: #ff00ff;"></i> /
    <i class="fa-square tfa" style="color: #f0f000;"></i> : Select the stroke
    color.
  - <i class="fa-marker tfa"></i> : Toggle between normal (opaque) and marker
    stroke (transparent, 8x wider).

- **Draw with the left mouse button** anywhere on the page content (the part
  between the two sidebars).

- To **stop drawing** and restore interactions with the page content, click the
  "Draw" button (<i class="fa-pen tfa"></i>) again. The annotations remain
  visible as an overlay over the page content.

- **Annotations aren't saved** and are cleared on page reload.

## Accounts

While sites can be viewed and used without an account, some functionality
(e.g. cloud-saved editors) requires logging in. t-doc uses
[OpenID Connect](https://openid.net/developers/how-connect-works/) providers
to manage authentication.

- To **log in**, select "<i class="fa-right-to-bracket tfa"></i> Log in" in the
  "User" menu (<i class="fa-user tfar"></i>), click the "Log in with ..." button
  for the desired identity provider, and follow the sign-in flow.

- To **manage the account**, select "<i class="fa-gear tfa"></i> Settings". The
  dialog shows the logins associated with the account, as well as repository
  access information (if available).

  - To associate a new login with the account, click the "Add login with ..."
    button for the desired identity provider.

  - To remove a login from the account, click the "Remove" button for the
    corresponding login.

- To **log out**, select "<i class="fa-gear tfa"></i> Settings" in the "User"
  menu (<i class="fa-user tfa"></i>), and click
  "<i class="fa-right-from-bracket tfa"></i> Log out".

Accounts are shared across all sites of a domain: logging into one site will
automatically log into all sites of that domain. Permissions, however, are
specific to each site.

### Account creation

Depending on the domain setup, accounts may be created automatically on first
login, or require manual account creation.

- For **automatically-created** accounts, simply log in as described above.
- For **manually-created** accounts, a temporary URL of the form
  `https://t-doc.org#?token=a1b2c3...` is provided by the domain administrator.
  Navigate to the URL to log in, then go to
  <i class="fa-user tfa"></i> / "<i class="fa-gear tfa"></i> Settings" and add
  one or more logins as described above.

### Local server

When viewing a site via the local server, the login dialog allows **logging in
as any user** without authentication, by providing the user name and clicking
"Log in".

The local server automatically sets up an **administrator account** named
`admin` that has all permissions.

## Impersonation

Users who have the `users:impersonate` permission on a site can impersonate
other users, i.e. they can **view and interact with the site as if they were
another user**. This is useful e.g. to check on students' progress on a coding
exercise, and help them when they are blocked.

- To **impersonate a user**, go to <i class="fa-user tfa"></i> /
  "<i class="fa-user-secret tfa"></i> Impersonate", select the desired user and
  click "Impersonate". The "User" menu button changes to
  <i class="fa-user-secret tfa"></i> to indicate that impersonation is active.

- To **stop impersonating**, go to <i class="fa-user tfa"></i> /
  "<i class="fa-user-secret tfa"></i> Impersonate" and click "Revert to self".

- Impersonation is configured **per browser tab** and persists across navigation
  and page reloads. Different tabs can impersonate distinct users (or not
  impersonate) simultaneously.

- Users who have the `users:no-impersonate` permission cannot be impersonated.

```{admonition} Warning
:class: danger
Impersonation presents some **risks** that impersonating users needs to be aware
of.

- **Running {rst:dir}`exec` code blocks** controlled by other users (i.e. via
  cloud-saved editors) is unsafe for certain runners (notably
  [`python`](/reference/exec.md#python)). The "Run" button for these blocks is
  colored red
  (<button class="tdoc fa-play"
    style="border-color: var(--pst-color-danger);
           background-color: var(--pst-color-danger-bg);"></button>).

  **Review the code carefully** before running it.
```
