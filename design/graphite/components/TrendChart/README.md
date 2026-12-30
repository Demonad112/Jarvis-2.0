Load over the last minute, as one line with a soft fill on a scale from 0 to 100, and the average beside the title.

- The colour is the height: ice when low, gold when it rises. When the last value passes 65% the whole line turns `acc`, above 85% `red`.
- A second line is dashed and grey, and a legend takes the place of the average.
- You provide `series`: at most two, each with `label` and `values` in percent; `from` and `mid` name the times on the axis.
