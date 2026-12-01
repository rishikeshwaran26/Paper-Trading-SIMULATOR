import { useEffect, useRef, useState } from "react";
import { CandlestickSeries, createChart, createSeriesMarkers } from "lightweight-charts";
import { api } from "../api.js";

const money = value => Number.isFinite(value) ? "₹" + value.toLocaleString("en-IN", {maximumFractionDigits: 3}) : "—";
const outcomes = {target:"Target reached", stop:"Stop reached", ambiguous:"Both touched in one minute · stop fill assumed", time:"Session exit"};

function CandleReplay({bars, trade, verified}) {
  const host = useRef(null);
  const graph = useRef(null);
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(false);
  const candle = bars[cursor];
  const entered = trade && candle.clock >= trade.entryTime;
  const exited = entered && candle.clock >= trade.exitTime;
  useEffect(() => {
    const chart = createChart(host.current, {
      autoSize: true,
      grid: {vertLines:{color:"#f4f4f5"},horzLines:{color:"#eeeeef"}},
      timeScale:{timeVisible:true,secondsVisible:false,rightOffset:2,minBarSpacing:1},
      rightPriceScale:{scaleMargins:{top:0.20,bottom:0.18}}
    });
    const series = chart.addSeries(CandlestickSeries, {upColor:"#157f3c",downColor:"#b93643",borderVisible:false,wickUpColor:"#157f3c",wickDownColor:"#b93643"});
    graph.current = {chart, series, markers:createSeriesMarkers(series,[]), lines:[]};
    return () => {graph.current=null; chart.remove();};
  }, []);
  useEffect(() => {
    const {chart,series,markers,lines} = graph.current;
    const visible = bars.slice(0,cursor+1).map(b => ({...b,time:b.time+19800}));
    series.setData(visible);
    for (const line of lines.splice(0)) series.removePriceLine(line);
    const marks = [];
    if (entered) {
      for (const [title,price,color] of [["Short",trade.entryPrice,"#364152"],["Target",trade.targetPrice,"#157f3c"],["Stop",trade.stopPrice,"#b93643"]]) {
        lines.push(series.createPriceLine({title,price,color,lineWidth:1}));
      }
      const entryBar = visible.find(b=>b.clock===trade.entryTime);
      if (entryBar) marks.push({time:entryBar.time,position:"aboveBar",shape:"arrowDown",color:"#364152",text:"Sell short"});
    }
    if (exited) {
      const exitBar = visible.find(b=>b.clock===trade.exitTime);
      if (exitBar) marks.push({time:exitBar.time,position:"belowBar",shape:"arrowUp",color:"#364152",text:"Buy back"});
    }
    markers.setMarkers(marks);
    chart.timeScale().setVisibleLogicalRange({from:Math.max(-2,cursor-115),to:Math.max(35,cursor+3)});
  }, [bars,cursor,trade,entered,exited]);
  useEffect(() => {
    if (!playing || cursor===bars.length-1) return;
    const id = setTimeout(()=>setCursor(cursor+1),180);
    return () => clearTimeout(id);
  }, [playing,cursor,bars.length]);
  function move(index) {
    setPlaying(false);
    setCursor(index);
  }
  return <>
    <div className="short-replay-session"><strong>{candle.clock} IST</strong><span>O {money(candle.open)} · H {money(candle.high)} · L {money(candle.low)} · C {money(candle.close)}</span></div>
    <div className="short-replay-chart" ref={host} aria-label="One-minute candlestick replay"/>
    <div className="short-controls">
      <button onClick={()=>move(0)}>Restart</button>
      <button disabled={cursor===bars.length-1} onClick={()=>setPlaying(!playing)}>{playing && cursor<bars.length-1 ? "Pause" : "Play"}</button>
      <button disabled={cursor===bars.length-1} onClick={()=>move(cursor+1)}>Next minute</button>
      <label>Replay minute <input type="range" min="0" max={bars.length-1} value={cursor} onChange={e=>move(Number(e.target.value))}/></label>
      <button disabled={cursor===bars.length-1} onClick={()=>move(bars.length-1)}>Show full session</button>
    </div>
    <p aria-live="polite">{entered ? "Short sale at "+money(trade.entryPrice)+" ("+trade.entryTime+" IST). Target "+money(trade.targetPrice)+" · Stop "+money(trade.stopPrice)+"." : verified ? "Waiting for the entry signal." : "Session excluded from the trade replay."}
    {" "}{exited && outcomes[trade.outcome]+". Bought back at "+money(trade.exitPrice)+" ("+trade.exitTime+" IST). Net return "+trade.net.toFixed(2)+"%."}
    {!trade && verified && cursor===bars.length-1 && "No entry triggered during this session."}</p>
  </>;
}

export default function ShortSessionChart({event}) {
  const [session,setSession] = useState(null);
  const [error,setError] = useState("");
  useEffect(()=>{
    let alive = true;
    api.gapSession(event.symbol,event.day).then(data=>{
      if (alive) setSession(data);
    }).catch(ex=>{if (alive) setError(ex.message);});
    return ()=>{alive=false;};
  }, [event.symbol,event.day]);
  const bars = session?.bars;
  const verified = event.status==="Verified" && session?.status==="Verified" && bars?.length===375;
  return <section className="short-session">
    <h4>{event.symbol} · {event.day}</h4>
    <p>Rally session {event.prior}{Number.isFinite(event.rally) && " · Prior high "+event.rally.toFixed(2)+"% above previous close"}
      {Number.isFinite(event.gap) && " · Opening gap "+event.gap.toFixed(2)+"%"} · {event.status}</p>
    {error ? <p role="alert">{error}</p>
      : session===null ? <p role="status">Loading one-minute candles…</p>
      : !bars?.length ? <p>No minute candles for this session.</p>
      : <CandleReplay bars={bars} trade={verified ? event.trade : null} verified={verified}/>}
  </section>;
}
