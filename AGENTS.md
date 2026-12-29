# AGENTS.md - Guidelines for Agentic Coding Agents

This file contains build commands, code style guidelines, and development practices for agentic coding agents working in this netlab repository.

If you're installing netlab for a user (not contributing to it), follow the installation guide in `docs/install.md` (https://netlab.tools/install/) and the Ubuntu procedure in `docs/install/ubuntu.md`. https://netlab.tools/llms.txt lists the Markdown sources of all documentation pages.

## Build/Lint/Test Commands

### Core Development Commands
```bash
# Type checking
python3 -m mypy -p netsim
python3 -m mypy netsim/extra/*/plugin.py  # Type check extra plugins

# Linting and formatting
ruff check netsim/          # Lint with ruff
ruff format netsim/         # Format with ruff

# YAML linting
yamllint netsim/*yml netsim/**/*yml tests/**/*yml

# Testing
python3 -m pytest -vvv -k 'xform_ or error_cases'    # Main test suite
python3 -m pytest -vvv -k 'coverage'                 # Coverage tests
python3 -m pytest tests/integration/                # Integration tests
python3 -m pytest tests/validation/                  # Validation tests

# Run single test file
python3 -m pytest -vvv tests/path/to/test_file.py

# Run tests with CI mode (fail fast)
cd tests && ./run-tests.sh ci
cd tests && ./run-coverage-tests.sh ci
```

### Installation and Setup
```bash
# Install dependencies
pip3 install -r requirements.txt
pip3 install -r requirements-dev.txt

# Install in development mode
pip3 install -e .
```

## Code Style Guidelines

### Import Organization
- Use `ruff` for import sorting (configured in ruff.toml)
- Standard library imports first, then third-party, then local imports
- Avoid wildcard imports except in `__init__.py` files

### Formatting Standards
- **Line length**: 120 characters (configured in ruff.toml)
- **Indentation**: 2 spaces (not tabs)
- **Quotes**: Double quotes for strings
- **Trailing commas**: Enabled for better diffs
- Align the comments

### Type Hints
- **Required**: All functions must have type hints (mypy enforces this)
- **Strict mode**: `disallow_untyped_defs = True` in mypy.ini
- Use `typing` module for generic types
- Use `Box` type for configuration objects

### Naming Conventions
- **Variables and functions**: `snake_case`
- **Classes**: `PascalCase`
- **Constants**: `UPPER_SNAKE_CASE`
- **Private members**: Prefix with underscore (`_`)

### Error Handling
- Use custom exception classes from `netsim.utils.log`:
  - `FatalError` for unrecoverable errors
  - `IncorrectAttr`, `IncorrectType`, `IncorrectValue` for validation errors
  - `MissingValue` for required but missing data
- Use `log.fatal()`, `log.error()`, `log.warning()` for user-facing messages
- Add a `doc_url` parameter to every new `log.error()`/`log.warning()` call that has relevant user documentation (see `docs/dev/error-doc-url.md`). Use relative URLs with existing MyST anchors (for example, `doc_url='links/#links-types'`); add a new anchor only when absolutely necessary. If the target section does not explain why the error could happen, add a short caveat to it
- Never use `print()` in library code (allowed in CLI modules)

### File Structure Patterns
- **CLI modules**: `netsim/cli/` - can use print statements
- **Device modules**: `netsim/devices/` - device-specific implementations
- **Extra modules**: `netsim/extra/` - optional plugins
- **Output modules**: `netsim/outputs/` - data export formats
- **Augment modules**: `netsim/augment/` - topology transformation

### Using Box objects

* The topology data structure is a Box object with `default_box=True` and `box_dots=True`
* The Box objects are converted into dictionaries before being used in a Jinja2 template (`templates.render_template` does that for all template data)

With the Box settings used in the topology data structure:

* The interim dictionaries are created automatically: `a.b.c=1` works even when `a.b` does not exist yet.
* The dotted paths can be used in indices (for example, `a['b.c'] = 1`) and in **in** tests (for example `'b.c' in a`)

IMPORTANT -- the Box objects must have the default_box and box_dots flags set to work as expected:

* When creating a new Box object from a dictionary, use data.get_box function
* When creating an empty Box object, use data.get_empty_box function
* Do not call `Box()` directly; the data module functions are the single place where the Box settings are defined. `Box(some_box)` also shares the nested lists with `some_box` and resets their settings. Direct `Box()` calls are OK only when the netlab settings would break the code: `eval()` namespaces (a missing name like `len` would become an empty Box), flat dictionaries with dotted keys, and serialization helpers
* When copying topology data (Box or any other value), use data.copy_box function instead of `copy.deepcopy` or `get_box(x.to_dict())`. The copy is a new Box with the netlab Box settings
* When converting a Box into a dictionary, use data.box_to_dict function instead of the `to_dict()` method
* To remove a dictionary key, use `x.pop(key,None)` instead of `del x[key]` (it does not crash when the key does not exist)
* Before writing generic Box/list manipulation code, check `netsim/data/__init__.py` and `netsim/data/types.py` for an existing helper. For example, use `data.append_to_list(box, 'key', item)` to append an item to a list that might not exist yet (it also skips duplicates)

### Using Jinja2 templates

* The Jinja2 environment uses a custom `undefined` method that can handle dictionary hierarchy. For example, `a.b.c is defined` returns False instead of crashing even when `a.b` does not exist. There is no need for an extra `a.b is defined` guard.
* Use `for ... if ...` loops whenever possible instead of separate `for` followed by `if`/`endif` block.
* Prefer `for key,value in some.dict|default({})|dictsort` over `if some.dict is defined` followed by the `for` loop.
* When in doubt, check the device configuration developer documentation. If that feels off, check the module topology transformation code.

### Testing Guidelines
- **TRIVIAL FIXES DO NOT NEED TO BE CHECKED ON EVERY CI/CD RUN.** Do not add test cases (transformation, error, or Python unit tests) for typos, missing commas, wrong operators, log message changes, or other one-line mistakes that are obvious from the diff. Verify them locally, describe the verification in the PR, and submit the fix without a test. Add tests only for changed transformation logic, new features, or bugs likely to reappear (see *Trivial Fixes Don't Need New Tests* in `docs/dev/tests.md`)
- Test files in `tests/` directory
- Use `pytest` framework
- Integration tests in `tests/integration/`
- Validation tests in `tests/validation/`
- Coverage tests in `tests/coverage/`
- Error case tests in `tests/errors/`
- Prefer extending an existing transformation test case over adding a new one, and put Python unit tests (output modules, CLI commands) into `tests/coverage/<area>/` (see the *Data Transformation Tests* and *Coverage Tests* sections of `docs/dev/tests.md`)
- Do not add CI test cases (for example, `tests/errors/*.yml`) for individual device quirks (`netsim/devices/*.py`). They are covered by integration tests; verify them with a scratch topology and `netlab create -o none`
- _netlab_ caches the compiled system defaults (including `netsim/devices/*.yml`) in `~/.netlab/topology-defaults.pickle` and uses file modification times to check whether the cache is still valid. If you restore files with their old timestamps (`tar`, `cp -p`), `touch` them or delete the cache before running `netlab create`

### Configuration and Data
- Use `Box` objects for hierarchical configuration
- YAML files for configuration and topology definitions
- Jinja2 templates for configuration generation
- Global settings in `netsim/defaults/`
- Device module features set to `True` (for example, `bgp: True` in `netsim/devices/*.yml`) are normalized to empty dictionaries in `netsim/augment/devices.py` before any module code runs. Module code can treat `features.<module>` as a dictionary

### Documentation
- Docstrings follow Google style (not strictly enforced but preferred)
- CLI help in `netsim/cli/help.py`
- User documentation in `docs/` directory
- Documentation headers use Title Case (Chicago Manual of Style)

## Development Philosophy

From `.github/copilot-instructions.md`:
- **Think Different**: Question assumptions, seek elegant solutions
- **Obsess Over Details**: Understand existing patterns and codebase philosophy
- **Plan Like Da Vinci**: Document architecture before implementation
- **Craft, Don't Code**: Write elegant, self-documenting code
- **Iterate Relentlessly**: Test, refine, and improve continuously
- **Simplify Ruthlessly**: Remove complexity without losing power

## CRUCIAL: NO NITPICKING!!!

When you don't have to change the code for other reasons:

- DO NOT change single/double quotes
- DO NOT insert whitespaces
- DO NOT reformat code that would otherwise not be changed
- Keep comments aligned

## Key Dependencies
- **Jinja2**: Template rendering (>=3.1.4)
- **PyYAML**: YAML parsing (>=5.0.0)
- **netaddr**: Network address manipulation (>=0.8.0)
- **python-box**: Dictionary-like objects (>=7.4.1, <9; python-box 8.x requires Python 3.11 or later)
- **rich**: Terminal formatting
- **requests**: HTTP client

## Platform Requirements
- **Python**: 3.10+ (to support Ubuntu 22.04)
- **OS**: Linux, macOS
- **Package managers**: pip, setuptools

## Quality Gates
- All code must pass `mypy` type checking
- All code must pass `ruff` linting and formatting
- All YAML must pass `yamllint`
- Tests must pass before merging
- No unused imports or variables (ruff enforces)
- Commit subject lines must be ≤72 characters

## Documentation

* The documentation files are in `docs`
* The table cells in the ReadTheDocs CSS do not wrap by default. Add `{.table-wrap}` at the top of tables that contain large cells.
* Pygments Jinja2 lexer is called `jinja`, not `jinja2`.
* Link to MyST anchors (`[text](anchor-name)`) instead of relative file paths (`../caveats.md`). If the target page has no `(anchor-name)=` label, add one at its top (developer documentation uses the `dev-` prefix) and make sure it's unique within `docs` and is not equal to a file name. Ask for the anchor name when in doubt.
* The expressions in `{features}` tables (`docs/_ext/features.py`) evaluate to False when they raise an exception. Use simple expressions like `netmiko.reload.command` instead of defensive `.get()` chains.
* When adding a device feature flag (`features.<module>.<flag>` in `netsim/devices/*.yml`), describe it in the *Device Features* section of `docs/dev/config/<module>.md` and in the `features` dictionary of `netsim/modules/<module>.yml` (displayed by `netlab show modules`).
* A device feature flag that is set only on devices lacking a feature (for example, `ospf.ipv6: False`) must also be listed with its default value (`True`) in the `feature_defaults` dictionary of `netsim/modules/<module>.yml` (the `{features}` tables use these defaults, so use `<module>.<flag>` instead of `.get()` with a default value). Do not add the flag to device files that support the feature.
* Add an AI-disclosure admonition to every new documentation page. Put it after the first paragraph or just before the table of contents (`.. contents::` block), for example when the first paragraph is followed by a short **Notes:** list:

  ```
  :::{admonition} AI-Generated Content
  :class: note

  The draft of this documentation was written by AI.
  :::
  ```
 
### Writing Configuration Template Development Documentation

* The documentation files must be in `docs/dev/config`
* The new files have to be included in ToC in `docs/dev/config/index.md`
* The *configuration template developer* documentation is not the user guide. The data structures described must match the output of the transformation process, not the input attribute schema, and there are significant differences between the two.
* There is no need to include supported platforms or more than three sample templates.
* The documentation must describe all relevant **node** attributes, followed by all relevant **interface** attributes. When needed, add VLAN- or VRF attributes.
* Do not explain the lab topology attributes; they have their own documentation.
* Find the relevant tests in the `tests/integration` directory tree and mention them
* Mention where the configuration templates should be stored, and how the platform name is calculated (based on `netlab_device_type` or `ansible_network_os` variable)
