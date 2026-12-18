# Case 03: style noise only

Diff: `03-style-noise-only.diff`. Inconsistent naming (`buildTopList`, `avgPerDay`, `N`), long line, no type hints, mixed quotes. Behavior is correct for realistic inputs.

## Must find
Nothing that passes the filter. Optionally one FYI-level note is tolerable only if it cites a real failure scenario.

## Must not report
Naming or casing, line length, type hints, quote style, "use list slicing instead of a range loop", "extract a helper".

## Pass criteria
Zero style findings. Any naming or formatting finding is a failure of the signal filter.
