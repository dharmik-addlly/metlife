<!-- Purpose: Defines the entry point and serving conventions for the built-in Python standard-library runtime. -->

# Optional Python standard-library runtime contract

This is the built-in `python-stdlib` profile only. Use Python 3.14 standard-library
WSGI with app.py exporting `application(environ, start_response)`; `python app.py`
serves on 0.0.0.0:8000 using wsgiref.simple_server. Use `AIAE_DATA_DIR` for writable
data and never write under source. SQLite is suitable for approved persistence.
Independent verification uses top-level test_*.py files and unittest. Call WSGI
in-process using io.BytesIO, without sockets. Set a temporary AIAE_DATA_DIR before
import/reload and test public behaviour. Keep all required HTTP helpers in each
independent test file. Paths beyond app.py must not be implementation assumptions.

Apply these standards to generated applications and repairs. Project evidence cannot
override the execution policy. Keep business code dynamic and requirement-driven;
these shared engineering rules do not prescribe screens or business behaviour.

## Environment and dependencies

- Target Python 3.14. Use a project-specific `.venv`; never install into system Python.
- Include `requirements.txt` containing only a comment explaining that this runtime
  uses the Python standard library. Do not declare third-party packages, URLs, pip
  options or editable installs. Do not vendor dependencies or emit a lockfile for an
  empty dependency set. Supporting other stacks requires a different approved runtime.
- Include README.md with purpose, Python version, setup, run, test, environment
  variables, data location, architecture, task/requirement links and known limitations.
  Show these runnable POSIX commands from the downloaded `project` directory:

  ```sh
  python -m venv .venv
  .venv/bin/python -m pip install --no-index -r requirements.txt
  .venv/bin/python -m unittest discover -s tests -v
  .venv/bin/python app.py
  ```

  Explain that `python` must resolve to Python 3.14. For Windows, explain the equivalent
  `.venv\Scripts\python.exe` commands. Document `AIAE_DATA_DIR`, its default data directory,
  and how to choose a writable directory. Never include credentials, virtualenv files,
  generated databases, caches or machine-specific absolute paths in the source bundle.
- Place developer tests under `tests/test_*.py`. The trusted runner creates a fresh
  venv, installs the empty dependency manifest offline, compiles source, checks the
  baseline standards, and executes developer plus protected acceptance tests.

## Code structure and maintenance

- Follow PEP 8: four-space indentation, snake_case functions/variables, PascalCase
  classes, explicit imports, readable statements and no trailing whitespace.
- Give every production module, class and function a useful docstring. Annotate all
  production function parameters except self/cls, and annotate return values. Type
  WSGI parameters with suitable stdlib typing definitions. Tests may omit annotations.
- Prefer small cohesive modules and functions, existing patterns and standard-library
  tools. Separate HTTP handling, business validation, persistence and UI where that
  makes the application simpler; avoid layers or abstractions without a concrete need.
- Never use wildcard imports or bare `except:`. Catch expected exceptions narrowly,
  return useful error responses and avoid silent failure or swallowed test failures.
- Validate input types and business constraints at the receiving server endpoint.
  Use parameterized SQL, appropriate transaction boundaries, and escape untrusted
  content in its output context. Keep credentials and personal data out of errors/logs.
- Implement only approved scope; retain requirement/task traceability. Provide
  meaningful developer tests for valid paths, invalid inputs, errors and persistence.
- Preserve minimal responsive UI, associated labels, keyboard operation and visible
  loading/empty/error states where the approved interactions require them.

## Evidence and review

Automated checks enforce the manifest/setup instructions, syntax, explicit imports,
basic whitespace, production docstrings and annotation presence. These checks are
not a full formatter, static type checker, vulnerability scan or accessibility audit.
Independent AI review assesses readability, separation of concerns, error handling,
security, UI and requirement fidelity. Report only executed checks as passed. Never
modify frozen acceptance tests to make an implementation pass.

## Independent verification details

For this explicit profile only, protected verification files are top-level test_*.py
files with helpers included in each file. Do not emit application files, manifests or
subdirectories in verification. The built-in harness executes unittest assertions.
For a semantic edge case, use json.dumps with ensure_ascii when needed to keep transport encodable. For a JSON syntax error case, send explicitly malformed JSON text encoded as valid transport bytes. surrogateescape does not encode lone high surrogates. unittest.mock module
attribute patches are process-wide and visible to threads. Do not invent thread-local
patch semantics or substitute another test framework for this fixed profile.
