// SPDX-FileCopyrightText: 2026 the OpenDogShow contributors
// SPDX-License-Identifier: AGPL-3.0-only

/**
 * Verifies that the eslint-plugin-boundaries configuration correctly blocks
 * illegal cross-layer and cross-context imports.
 *
 * Seam: the `boundaries/dependencies` ESLint rule, configured in eslint.config.js.
 *
 * ADR-0020: the @ods/* workspace packages were replaced by a single src/ tree
 * with relative imports. Cross-context imports are now relative paths to another
 * context's folder; the same-context `capture` constraint plus `default:
 * 'disallow'` blocks them. The ADR-0013 `UserId`-ownership specifier ban (which
 * was keyed on the `@ods/kernel` module source) is no longer a boundaries rule —
 * the kernel barrel does not export `UserId`/`asUserId`/`ExhibitorId`/
 * `asExhibitorId`, so importing them from the kernel is a `tsc` error, and the
 * cross-context ban prevents importing them from IAM directly.
 */

import { describe, it, expect, vi, beforeAll, afterAll } from 'vitest';
import { ESLint } from 'eslint';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { resolve, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

// Each distinct virtual `check.ts` path gets its own type-aware "default
// project" (an isolated single-file TS program, via the parser's
// `allowDefaultProject`) the first time `lint()` uses it — slow enough on a
// cold cache to occasionally exceed the default 5s test timeout.
vi.setConfig({ testTimeout: 30_000 });

const rootDir = resolve(dirname(fileURLToPath(import.meta.url)), '../..');

// An import the resolver cannot follow to a file gives the rule nothing to
// classify, so an "allows" probe would pass whatever the policy says. Every
// relative specifier a probe imports must therefore name a real source file.
function expectImportsResolve(code: string, fromFile: string): void {
    for (const [, specifier = ''] of code.matchAll(/from '(\.[^']+)'/g)) {
        const target = resolve(dirname(fromFile), specifier.replace(/\.js$/, '.ts'));
        expect(existsSync(target), `probe import ${specifier} must resolve to a file`).toBe(true);
    }
}

// Helper: run the root eslint.config.js on a code snippet at a virtual path.
async function lint(code: string, virtualPath: string): Promise<string[]> {
    expectImportsResolve(code, resolve(rootDir, virtualPath));
    const eslint = new ESLint({ cwd: rootDir });
    const results = await eslint.lintText(code, {
        filePath: resolve(rootDir, virtualPath),
        warnIgnored: false,
    });
    return ruleMessages(results);
}

// A probe ESLint cannot parse runs no rule at all, so it too would pass any
// "allows" test: a fatal message fails the probe instead.
function ruleMessages(results: ESLint.LintResult[]): string[] {
    const messages = results.flatMap((r) => r.messages);
    const fatal = messages.filter((m) => m.fatal).map((m) => m.message);
    expect(fatal, 'the probe must parse').toEqual([]);
    return messages.filter((m) => m.ruleId === 'boundaries/dependencies').map((m) => m.message);
}

// Virtual files in a context that does not exist on disk: enough for probes
// whose import target lives in another context or the shared kernel.
const domainPath = 'src/boundary-probe/domain/check.ts';
const infraPath = 'src/boundary-probe/infrastructure/check.ts';
const applicationPath = 'src/boundary-probe/application/check.ts';
const interfacesPath = 'src/boundary-probe/interfaces/check.ts';

// A same-context probe needs a real target in its own context. IAM has real
// domain, application and infrastructure files, so those probes start in iam.
// The parser's default project takes at most eight virtual paths, so the
// probes share these seven (eslint.config.js `allowDefaultProject`).
const iamDomainPath = 'src/iam/domain/check.ts';
const iamInfrastructurePath = 'src/iam/infrastructure/check.ts';
const iamInterfacesPath = 'src/iam/interfaces/check.ts';
const iamInfrastructureImport = `import { FakeIdentityProvider } from '../infrastructure/persistence/inmemory/index.js';\n`;

// ── Cross-layer violations ─────────────────────────────────────────────────

describe('cross-layer boundary enforcement', () => {
    it('blocks domain layer from importing infrastructure', async () => {
        const violations = await lint(iamInfrastructureImport, iamDomainPath);
        expect(violations.length, 'expected a boundaries/dependencies error').toBeGreaterThan(0);
    });

    it('allows infrastructure layer to import domain', async () => {
        const violations = await lint(
            `import type { User } from '../domain/model/user/user.js';\n`,
            iamInfrastructurePath,
        );
        expect(violations, 'infra → domain should be allowed').toHaveLength(0);
    });
});

// ── Cross-context violations ───────────────────────────────────────────────

describe('cross-context boundary enforcement', () => {
    // A relative import that crosses into another context's source tree. The
    // target (src/iam/domain/user.ts) matches a `context-domain` element with a
    // different captured contextName, so it falls through to `default: 'disallow'`.
    it('blocks domain from importing another context via a relative path', async () => {
        const violations = await lint(
            `import type { User } from '../../iam/domain/model/user/user.js';\n`,
            domainPath,
        );
        expect(
            violations.length,
            'cross-context relative import from domain expected a boundaries/dependencies error',
        ).toBeGreaterThan(0);
    });

    it('blocks infrastructure from importing another context via a relative path', async () => {
        const violations = await lint(
            `import type { User } from '../../iam/domain/model/user/user.js';\n`,
            infraPath,
        );
        expect(
            violations.length,
            'cross-context relative import from infra expected a boundaries/dependencies error',
        ).toBeGreaterThan(0);
    });

    it('allows domain to import the shared kernel', async () => {
        const violations = await lint(
            `import type { ClubId } from '../../Shared/index.js';\n`,
            domainPath,
        );
        expect(violations, 'domain → kernel should be allowed').toHaveLength(0);
    });
});

// ── ADR-0028: rulesets Published Language and IAM ACL ──────────────────────

// Split into several sibling describes (rather than one nested under a shared
// 'ADR-0028' parent) so no single describe callback's line count creeps back
// up as cases are added — max-lines-per-function counts a describe's nested
// it/describe callbacks as part of its own body.

describe('ADR-0028: rulesets barrel — every layer and context may import it', () => {
    it('allows domain to import the rulesets barrel', async () => {
        const violations = await lint(
            `import type { RulesetId } from '../../rulesets/index.js';\n`,
            domainPath,
        );
        expect(violations, 'domain → rulesets index should be allowed').toHaveLength(0);
    });

    it('allows application to import the rulesets barrel', async () => {
        const violations = await lint(
            `import type { RulesetId } from '../../rulesets/index.js';\n`,
            applicationPath,
        );
        expect(violations, 'application → rulesets index should be allowed').toHaveLength(0);
    });

    it('allows interfaces to import the rulesets barrel', async () => {
        const violations = await lint(
            `import type { RulesetId } from '../../rulesets/index.js';\n`,
            interfacesPath,
        );
        expect(violations, 'interfaces → rulesets index should be allowed').toHaveLength(0);
    });
});

describe('ADR-0028: rulesets barrel — infrastructure and other contexts', () => {
    it('allows infrastructure to import the rulesets barrel', async () => {
        const violations = await lint(
            `import type { RulesetId } from '../../rulesets/index.js';\n`,
            infraPath,
        );
        expect(violations, 'infrastructure → rulesets index should be allowed').toHaveLength(0);
    });

    it('allows a second context to import the rulesets barrel', async () => {
        const violations = await lint(
            `import type { RulesetId } from '../../rulesets/index.js';\n`,
            iamDomainPath,
        );
        expect(violations, 'iam domain → rulesets index should be allowed').toHaveLength(0);
    });

    it('blocks domain from a deep import into rulesets internals', async () => {
        const violations = await lint(
            `import { resolveEffectiveRuleset } from '../../rulesets/domain/service/resolve-effective-ruleset.js';\n`,
            domainPath,
        );
        expect(
            violations.length,
            'domain → rulesets deep path expected a boundaries/dependencies error',
        ).toBeGreaterThan(0);
    });
});

describe('ADR-0028: iam barrel — infrastructure-only', () => {
    it('allows infrastructure to import the IAM barrel', async () => {
        const violations = await lint(
            `import type { IdentitySnapshot } from '../../iam/index.js';\n`,
            infraPath,
        );
        expect(violations, 'infrastructure → iam index should be allowed').toHaveLength(0);
    });

    it('blocks infrastructure from a deep import into iam internals', async () => {
        const violations = await lint(
            `import type { User } from '../../iam/domain/model/user/user.js';\n`,
            infraPath,
        );
        expect(
            violations.length,
            'infrastructure → iam deep path expected a boundaries/dependencies error',
        ).toBeGreaterThan(0);
    });
});

describe('ADR-0028: iam barrel — blocked outside infrastructure', () => {
    it('blocks domain from importing the IAM barrel', async () => {
        const violations = await lint(
            `import type { IdentitySnapshot } from '../../iam/index.js';\n`,
            domainPath,
        );
        expect(
            violations.length,
            'domain → iam index expected a boundaries/dependencies error',
        ).toBeGreaterThan(0);
    });

    it('blocks application from importing the IAM barrel', async () => {
        const violations = await lint(
            `import type { IdentitySnapshot } from '../../iam/index.js';\n`,
            applicationPath,
        );
        expect(
            violations.length,
            'application → iam index expected a boundaries/dependencies error',
        ).toBeGreaterThan(0);
    });
});

describe('ADR-0028: iam barrel — blocked for interfaces', () => {
    it('blocks interfaces from importing the IAM barrel', async () => {
        const violations = await lint(
            `import type { IdentitySnapshot } from '../../iam/index.js';\n`,
            interfacesPath,
        );
        expect(
            violations.length,
            'interfaces → iam index expected a boundaries/dependencies error',
        ).toBeGreaterThan(0);
    });
});

// Every context in src/ today is rulesets or iam, both published along the
// context map, so a third context's index exists only in a throwaway tree
// under the OS temp dir. The root eslint.config.js lints that tree with its
// own policies; only the roots (cwd, tsconfig, boundaries root, resolver
// project) are pointed at the tree, so nothing is written into this repo.
function writeProbeTree(): string {
    const tree = mkdtempSync(join(tmpdir(), 'boundary-probe-'));
    const write = (path: string, text: string): void => {
        mkdirSync(dirname(join(tree, path)), { recursive: true });
        writeFileSync(join(tree, path), text);
    };
    const rootTsconfig = JSON.parse(readFileSync(resolve(rootDir, 'tsconfig.json'), 'utf8')) as {
        compilerOptions: unknown;
    };
    const compilerOptions = rootTsconfig.compilerOptions;
    write('tsconfig.json', JSON.stringify({ compilerOptions, include: ['src/**/*.ts'] }));
    write('src/probe-published/index.ts', 'export type ProbeId = string;\n');
    write('src/probe-published/domain/probe.ts', 'export type ProbeName = string;\n');
    return tree;
}

async function lintInTree(tree: string, code: string, path: string): Promise<string[]> {
    const file = join(tree, path);
    expectImportsResolve(code, file);
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, code);
    const eslint = new ESLint({
        cwd: tree,
        overrideConfigFile: resolve(rootDir, 'eslint.config.js'),
        overrideConfig: {
            languageOptions: { parserOptions: { tsconfigRootDir: tree } },
            settings: {
                'boundaries/root-path': tree,
                'import/resolver': {
                    typescript: { alwaysTryTypes: true, project: join(tree, 'tsconfig.json') },
                },
            },
        },
    });
    const results = await eslint.lintFiles([file]);
    return ruleMessages(results);
}

describe('ADR-0028: cross-context index import (not rulesets/iam)', () => {
    let tree = '';

    beforeAll(() => {
        tree = writeProbeTree();
    });

    afterAll(() => {
        rmSync(tree, { recursive: true, force: true });
    });

    it("blocks any context from importing another context's index", async () => {
        const violations = await lintInTree(
            tree,
            `import type { ProbeId } from '../../probe-published/index.js';\n`,
            'src/probe-consumer/domain/check.ts',
        );
        expect(
            violations.length,
            'cross-context index import (not rulesets/iam) expected a boundaries/dependencies error',
        ).toBeGreaterThan(0);
    });

    // Control: the same tree classifies a legal import as legal, so the block
    // above comes from the policy rather than from a misread tree.
    it('allows a context in the probe tree to import its own domain', async () => {
        const violations = await lintInTree(
            tree,
            `import type { ProbeName } from './probe.js';\n`,
            'src/probe-published/domain/check.ts',
        );
        expect(violations, 'same-context domain import should be allowed').toHaveLength(0);
    });
});

// ── Interfaces layer (ADR-0021) ────────────────────────────────────────────

describe('interfaces layer boundary enforcement', () => {
    it('blocks interfaces from importing infrastructure', async () => {
        const violations = await lint(iamInfrastructureImport, iamInterfacesPath);
        expect(
            violations.length,
            'interfaces → infrastructure must be blocked (ADR-0021: interfaces never imports infrastructure)',
        ).toBeGreaterThan(0);
    });

    it('allows interfaces to import same-context application', async () => {
        const violations = await lint(
            `import { AuthenticateHandler } from '../application/authenticate/authenticate.js';\n`,
            iamInterfacesPath,
        );
        expect(violations, 'interfaces → application should be allowed').toHaveLength(0);
    });

    it('allows interfaces to import the shared kernel', async () => {
        const violations = await lint(
            `import type { ClubId } from '../../Shared/index.js';\n`,
            interfacesPath,
        );
        expect(violations, 'interfaces → kernel should be allowed').toHaveLength(0);
    });
});
