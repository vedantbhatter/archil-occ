# toolbox

A monorepo of small, independent Python packages under `pkgs/`. Each package is one
module plus its tests and does not import any other package.

| Package | What it does |
|---|---|
| `pkgs/slug` | URL slugs |
| `pkgs/roman` | Roman numerals |
| `pkgs/duration` | Parse durations like `1h30m` |
| `pkgs/semver` | Semantic version helpers |
| `pkgs/stats` | Basic statistics |
| `pkgs/wrap` | Word wrapping |

Run one package's tests from its directory: `cd pkgs/<name> && python3 -m unittest -q`.
