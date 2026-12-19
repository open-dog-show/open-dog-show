// SPDX-FileCopyrightText: 2026 the OpenDogShow contributors
// SPDX-License-Identifier: AGPL-3.0-only

// Prettier formats this repository's own staged files. The harness's installed
// paths are dropped first (#234): the harness locks them, .prettierignore skips
// them anyway, and listing hundreds of them overflows Windows' command line.
import path from 'node:path';
import process from 'node:process';

const HARNESS = [
    /^harness\//,
    /^payload-lock\.yml$/,
    /^\.github\/workflows\/harness-[^/]*\.yml$/,
    /^\.claude\/skills\//,
    /^\.claude\/rules\//,
];

// Each staged file by its path from the repository's root, with forward slashes.
const relative = (file) => path.relative(process.cwd(), file).split(path.sep).join('/');

const ownFiles = (files) =>
    files.map(relative).filter((file) => !HARNESS.some((pattern) => pattern.test(file)));

export default {
    '**/*': (files) => {
        const own = ownFiles(files);
        return own.length === 0
            ? []
            : `prettier --write --ignore-unknown ${own.map((file) => `"${file}"`).join(' ')}`;
    },
};
