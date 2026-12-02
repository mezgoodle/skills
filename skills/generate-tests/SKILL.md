---
name: generate-tests
description: >-
  Generate unit and integration tests for any programming language and framework by detecting
  project structure, test runner configuration, and naming conventions. Use when adding tests for
  new features, bugfixes, services, APIs, or modules.
license: MIT
compatibility: >-
  Cross-platform across Agent Skills environments. Requires local filesystem access and the
  project's existing test runner in the shell.
---

# Generate Tests

Generate idiomatic unit and integration tests tailored to the target repository's actual language, framework, test runner, and conventions.

> **Approval rule**: Do not install new test dependencies or modify package/build configuration (`package.json`, `pyproject.toml`, `pom.xml`, `*.csproj`, etc.) without explicit user approval.

## Step-by-Step Workflow

### 1. Identify Language and Framework
Inspect repository root manifests and source files to determine:
- **Language(s)**: Python, TypeScript/JavaScript, Go, Rust, Java/Kotlin, C#, etc.
- **Runtime / Framework**: e.g., FastAPI/Django, Express/NestJS/Next.js/React, Spring Boot, ASP.NET Core, Gin, Axum.

### 2. Inspect Project Structure & Test Configuration
Locate existing test files and configuration before writing anything:
- **Python**: `pyproject.toml`, `pytest.ini`, `setup.cfg`, `tests/` (`pytest` or `unittest`).
- **JS/TS**: `package.json`, `vitest.config.*`, `jest.config.*`, `playwright.config.*`, `*.test.*` / `*.spec.*` or `__tests__/`.
- **Java / Kotlin**: `pom.xml`, `build.gradle*`, `src/test/`.
- **C# / .NET**: `*.csproj`, `*.Tests/` (xUnit, NUnit, MSTest).
- **Go**: `go.mod`, `*_test.go`.
- **Rust**: `Cargo.toml`, `#[cfg(test)]` or `tests/`.

If no test framework is configured, report this to the user and ask before adding one (or use the language's built-in standard library runner such as `unittest` or `go test`).

### 3. Follow Existing Conventions
Mirror the repository's existing patterns:
- File placement (co-located `*.spec.ts` vs. mirrored `tests/` directory).
- Naming conventions for test files, test suites, and test functions.
- Existing shared fixtures, factories, test helpers, and assertion libraries.
- Use only dependencies already declared in the project.

### 4. Design Test Cases & Isolation
Cover both:
- **Happy path**: Expected outputs, state transitions, and return values.
- **Edge cases & errors**: Invalid inputs, boundary values, missing records, auth/permission failures, and exception paths.

Isolate external dependencies:
- **Network & third-party APIs**: Always mock HTTP clients, SDKs, and external services using the project's existing mocking tools (`unittest.mock`, `vi.mock`, `jest.mock`, Mockito, Moq, interface stubs). Never make live network calls in unit tests.
- **Databases & filesystems**: Use existing transactional test fixtures, in-memory/test databases, temporary directories, or repository mocks.

### 5. Run Only Relevant Checks
Execute the targeted test command for the newly created or modified test file(s) rather than unrelated suites:
- Python: `pytest path/to/test_file.py -v` or `python3 -m unittest path/to/test_file.py`
- Node/TS: `npx vitest run path/to/file.test.ts` or `npx jest path/to/file.test.ts`
- Go: `go test ./path/to/pkg -run TestName -v`
- Rust: `cargo test test_name`
- .NET / Java: `dotnet test --filter ...` / `mvn test -Dtest=...`

## Error Handling & Limitations
- If tests fail due to a bug in the production code under test, report the failure clearly instead of weakening assertions.
- If a target module relies on untestable global state or missing abstractions, document the limitation and ask before refactoring production code.
