# Installation

This page covers installing plcc-ng via pip.
Additional installation methods will be documented here as they become available.

## Requirements

- Python 3.12 or later
- Java JDK 21 or later (only needed if implementing semantics in Java)

## Install

```bash
pip install plcc-ng
```

Verify the installation:

```bash
plcc-version
```

## Windows and OneDrive

If you can, keep your projects in a folder that OneDrive does not sync, such as
`C:\Users\<you>\plcc`. OneDrive uploads every file that plcc-ng generates, and
can get in the way while plcc-ng replaces them.

Your Desktop and Documents folders may be in OneDrive even if you did not choose
it. To check, open your project folder in File Explorer, click the address bar,
and look for `OneDrive` in the path.

If plcc-ng reports that it cannot remove a file or directory, close any program
that is using it and try again. If that does not help, delete the `plcc-ng`
directory in your project; the next build creates it again.

## Upgrade

```bash
pip install --upgrade plcc-ng
```

Verify the new version:

```bash
plcc-version
```

Check the [release notes](https://github.com/ourPLCC/plcc-ng/releases) for breaking changes between versions before upgrading.

## Pin a specific version

To install a specific version:

```bash
pip install plcc-ng==X.Y.Z
```

To pin in `requirements.txt`:

```
plcc-ng==X.Y.Z
```

To pin in `pyproject.toml`:

```toml
[project]
dependencies = [
    "plcc-ng==X.Y.Z",
]
```

Check which version is currently installed:

```bash
plcc-version
```

## Uninstall

```bash
pip uninstall plcc-ng
```
