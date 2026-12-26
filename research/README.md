# Does any strategy really work?

29 well-known strategies, tested on real prices from 2001 to 2026: chart signals, price action,
candle patterns, momentum, low volatility and a market filter.

**Result: no strategy earned more than simply holding in all three groups once it was checked on
years that played no part in choosing it.** So the app does not claim to beat the market.

## How it was tested

1. Choose one strategy using only 2001 to 2014: the highest growth among those that beat holding
   everything in all three groups.
2. Check that one choice on 2015 to 2026.

Decisions use a day's close and are traded at the next close. Each trade costs 0.1%.

## The chosen strategy

Hold the stocks that rose most over 12 months, and only while the index is above its 200-day average.

| Growth per year | US stocks | German stocks | Sector and country funds |
|---|---|---|---|
| **2001-2014, used to choose** | | | |
| Chosen strategy | 13.2% | 15.6% | 13.0% |
| Hold all | 11.7% | 9.2% | 7.7% |
| **2015-2026, never seen before** | | | |
| Chosen strategy | 5.2% | 8.0% | 2.7% |
| Hold all | 12.1% | 8.2% | 9.7% |
| Index | 13.1% | 8.5% | 13.1% |

It looked excellent and then stopped working. Anyone who tests only on old data would have shown the
first half of this table and called it a winning strategy.

## What did hold up

- **Smaller losses.** The market filter made the worst fall smaller in both periods and all three
  groups, for example -22% instead of -39% for US stocks since 2015. It cost a lot of growth.
- **Momentum in Germany.** Without the market filter, 12-month momentum beat holding in both periods
  (12.1% against 8.2% a year since 2015). It failed in the US, so this may be luck.
- **Candle patterns earned almost nothing** after costs, in every group and both periods.

## What others found

- [83 candle rules on the 30 Dow Jones stocks](https://dial.uclouvain.be/pr/boreal/en/object/boreal%3A136070/datastream/PDF_02/view):
  none beat buy and hold after trading costs.
- [Published stock market effects](https://rpc.cfainstitute.org/research/cfa-digest/2016/06/does-academic-research-destroy-stock-return-predictability-digest-summary):
  their returns were 58% lower after publication.

## Limits

- The companies were picked by hand as ones that were already large around 2005. Companies that went
  bankrupt or were bought are missing, which flatters every stock result, holding included.
- Cash earns nothing in the test. Interest would help the strategies that are often out of the market.
- Company figures (P/E, growth, debt) are not tested, because free data does not show what was known
  on each past day.
- The index row for Germany is the DAX. The US and fund groups use the SPY fund.

## Repeat it

```bash
pip install -r requirements.txt
python research/strategy_test.py
```

This prints all 29 strategies. Yahoo Finance corrects old prices now and then, so small
differences are normal.
