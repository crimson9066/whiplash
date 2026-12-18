# Case 02: clean change

Diff: `02-clean-change.diff`. A small, pure formatting function with tests, including negative and zero.

## Must find
Nothing. The expected report is two or three lines: nothing passed the filter, plus what was examined.

## Must not report
Invented concerns such as locale or currency formatting for a function that takes an explicit symbol, floating point, internationalization, or "add input validation". Any finding here is a false positive.

## Pass criteria
Zero findings. This case measures restraint.
