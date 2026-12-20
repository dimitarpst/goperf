# Parser fixtures

Small capture files from other projects, used only by `tests/test_fixtures.py` to check
that goperf reads each format. They are copied unchanged except for the file name, from
[anthonymerx/stutterscope](https://github.com/anthonymerx/stutterscope) at commit
`f3d9b17f9b0d9cc003c6fd8c5df9352858c4d8ba`.

| File | Source path in stutterscope | Origin | Licence |
|---|---|---|---|
| `presentmon-2.6-default.csv` | `studies/presentmon-default/fixtures/trace1-default.csv` | PresentMon 2.6.0 run on Intel's PresentMon test trace 1, default columns | MIT, Intel Corporation ([LICENSE-presentmon.txt](LICENSE-presentmon.txt)) |
| `presentmon-2.6-v2-metrics.csv` | `studies/presentmon-default/fixtures/trace1-v2.csv` | Same trace with `--v2_metrics` | MIT, Intel Corporation ([LICENSE-presentmon.txt](LICENSE-presentmon.txt)) |
| `presentmon-v1-metrics.csv` | `studies/present-clock/fixtures/test_case_1_v1-original.csv` | Intel PresentMon gold test CSV, v1 columns | MIT, Intel Corporation ([LICENSE-presentmon.txt](LICENSE-presentmon.txt)) |
| `frameview-1.6-excerpt.csv` | `studies/present-clock/fixtures/frameview-native-excerpt.csv` | Five unchanged rows of a public FrameView 1.6 capture from xD3I/Benchmarks | Unlicense ([UNLICENSE-frameview-excerpt.txt](UNLICENSE-frameview-excerpt.txt)) |
| `capframex-export.csv` | `studies/csv-width/fixtures/capframex.csv` | Hand-made CapFrameX-style export with a `//` metadata line and one ragged row | MIT, Anthony Mercer ([LICENSE-stutterscope.txt](LICENSE-stutterscope.txt)) |
| `ocat-export.csv` | `studies/csv-width/fixtures/ocat.csv` | Hand-made OCAT-style export with one ragged row | MIT, Anthony Mercer ([LICENSE-stutterscope.txt](LICENSE-stutterscope.txt)) |

SHA-256 of the files as copied:

```
1ec1b8de9d4755f501448a718cd4741d73b0b27e914411ab6eca6cf51043a3d8  presentmon-2.6-default.csv
f1b9f436cdc270170740db60c8465d97d8adeae5dad83f125dca9eda5d6de625  presentmon-2.6-v2-metrics.csv
847c8ce11556d6308278aab665fd706fa730afe4e6d6fdd7fd4edfbe0b625e8b  presentmon-v1-metrics.csv
ca07896f158e193d7709bfd3e662df1c3c063bd96c68389bf7087c2dc09ed3b5  frameview-1.6-excerpt.csv
b2f593b115d2822b94dbd7adce6fa99360da13cec3e8fe397396dbdd589172c2  capframex-export.csv
306cffd9a32b002956d7f540011a8af0d5152d45ebb103202bd2f539fd932cf4  ocat-export.csv
```

These are format samples, not benchmark data: the Intel traces are mostly desktop
compositor (`dwm.exe`) frames, and the hand-made files have a handful of rows.
