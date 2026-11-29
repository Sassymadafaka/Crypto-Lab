"""Deterministic OHLC execution assumptions for paper backtests, not tick simulation."""

def exit_trade(rows,entry,stop_loss,take_profit):
 """Open gaps fill at open. Within a bar where both barriers are crossed, assume stop first."""
 stop=entry*(1-stop_loss) if stop_loss else None;take=entry*(1+take_profit) if take_profit else None
 for i,r in enumerate(rows):
  if stop is not None and r['o']<=stop:return i,r['o'],'stop gap'
  if take is not None and r['o']>=take:return i,r['o'],'target gap'
  if stop is not None and r['l']<=stop:return i,stop,'ambiguous: stop first' if take is not None and r['h']>=take else 'stop'
  if take is not None and r['h']>=take:return i,take,'target'
 return len(rows)-1,rows[-1]['c'],'horizon close'


def cost_fraction(slippage,spread_bps,impact_bps,notional,prior_turnover):
 """Scenario estimate: half-spread plus square-root participation impact. Prior completed bar only; same estimate on exit. Not observed order book execution."""
 import math
 if impact_bps and (prior_turnover<=0 or notional>prior_turnover):return None
 return min(.49,slippage+spread_bps/20000+(impact_bps/10000*math.sqrt(notional/prior_turnover) if impact_bps else 0))
