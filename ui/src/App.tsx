import { useEffect, useState } from 'react';
import { ShieldCheck, Cpu, AlertTriangle, Play, CheckCircle2, ChevronDown, ChevronUp } from 'lucide-react';

interface Finding {
  finding_id: string;
  leak_type: string;
  title: string;
  explanation: string;
  amount_paise: number;
  confidence: number;
  evidence: any[];
  sql: string;
  recovery_action_type: string;
  source: string;
  recovery_action: {
    title: string;
    description: string;
    payload: any;
  };
}

export function App() {
  const [activeTab, setActiveTab] = useState<'findings' | 'eval' | 'rejected'>('findings');
  const [sourceFilter, setSourceFilter] = useState<'all' | 'detector' | 'discovery'>('all');
  const [findings, setFindings] = useState<Finding[]>([]);
  const [summary, setSummary] = useState<any>(null);
  const [evalData, setEvalData] = useState<any>(null);
  const [rejectedData, setRejectedData] = useState<any[]>([]);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [actionResult, setActionResult] = useState<any>(null);

  useEffect(() => {
    fetch('http://localhost:8000/api/summary')
      .then(res => res.json())
      .then(data => setSummary(data))
      .catch(console.error);

    fetch(`http://localhost:8000/api/findings?source=${sourceFilter}`)
      .then(res => res.json())
      .then(data => setFindings(data))
      .catch(console.error);

    fetch('http://localhost:8000/api/eval')
      .then(res => res.json())
      .then(data => setEvalData(data))
      .catch(console.error);

    fetch('http://localhost:8000/api/rejected')
      .then(res => res.json())
      .then(data => setRejectedData(data))
      .catch(console.error);
  }, [sourceFilter]);

  const formatINR = (paise: number) => {
    const rupees = paise / 100;
    return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(rupees);
  };

  const handleTriggerRecovery = (payload: any) => {
    fetch('http://localhost:8000/api/trigger-recovery', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })
      .then(res => res.json())
      .then(data => setActionResult(data))
      .catch(console.error);
  };

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 flex flex-col font-sans">
      {/* Header Bar */}
      <header className="border-b border-slate-800 bg-slate-950/80 px-6 py-4 flex items-center justify-between backdrop-blur">
        <div className="flex items-center space-x-3">
          <div className="p-2 bg-indigo-600/20 text-indigo-400 rounded-lg border border-indigo-500/30">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white flex items-center gap-2">
              RECOUP <span className="text-xs bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 px-2 py-0.5 rounded font-mono">TRACK 3</span>
            </h1>
            <p className="text-xs text-slate-400">AI Revenue Leak Detection & Proven Audit Recovery</p>
          </div>
        </div>

        {summary && (
          <div className="flex items-center gap-6 bg-slate-900/90 border border-slate-800 px-4 py-2 rounded-lg font-mono">
            <div>
              <span className="text-xs text-slate-400 block">TOTAL RECOVERABLE</span>
              <span className="text-lg font-bold text-emerald-400">{formatINR(summary.total_recoverable_inr * 100)}</span>
            </div>
            <div className="h-8 w-px bg-slate-800" />
            <div>
              <span className="text-xs text-slate-400 block">FINDINGS</span>
              <span className="text-sm font-semibold text-slate-200">{summary.total_findings_count}</span>
            </div>
            <div className="h-8 w-px bg-slate-800" />
            <div className="text-xs text-slate-400">
              <div>Detectors: <span className="text-indigo-400 font-semibold">{summary.detector_count}</span></div>
              <div>Discovered: <span className="text-amber-400 font-semibold">{summary.discovered_count}</span></div>
            </div>
          </div>
        )}
      </header>

      {/* Main Container */}
      <div className="flex-1 max-w-7xl w-full mx-auto p-6 space-y-6">
        {/* Navigation & Controls */}
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div className="flex gap-2">
            <button
              onClick={() => setActiveTab('findings')}
              className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors ${
                activeTab === 'findings' ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:bg-slate-800'
              }`}
            >
              Findings Console
            </button>
            <button
              onClick={() => setActiveTab('rejected')}
              className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors flex items-center gap-2 ${
                activeTab === 'rejected' ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:bg-slate-800'
              }`}
            >
              <Cpu className="w-4 h-4 text-amber-400" /> Rejected Hypotheses ({rejectedData.length})
            </button>
            <button
              onClick={() => setActiveTab('eval')}
              className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors ${
                activeTab === 'eval' ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:bg-slate-800'
              }`}
            >
              Eval Benchmark
            </button>
          </div>

          {activeTab === 'findings' && (
            <div className="flex items-center gap-2 bg-slate-950 p-1 rounded-lg border border-slate-800 text-xs">
              <button
                onClick={() => setSourceFilter('all')}
                className={`px-3 py-1.5 rounded-md font-medium ${sourceFilter === 'all' ? 'bg-slate-800 text-white' : 'text-slate-400'}`}
              >
                All Sources
              </button>
              <button
                onClick={() => setSourceFilter('detector')}
                className={`px-3 py-1.5 rounded-md font-medium ${sourceFilter === 'detector' ? 'bg-indigo-950 text-indigo-300 border border-indigo-800' : 'text-slate-400'}`}
              >
                Detectors Only
              </button>
              <button
                onClick={() => setSourceFilter('discovery')}
                className={`px-3 py-1.5 rounded-md font-medium ${sourceFilter === 'discovery' ? 'bg-amber-950 text-amber-300 border border-amber-800' : 'text-slate-400'}`}
              >
                Discovered by Agent
              </button>
            </div>
          )}
        </div>

        {/* Tab 1: Findings */}
        {activeTab === 'findings' && (
          <div className="space-y-4">
            {findings.map(f => {
              const isExpanded = expandedId === f.finding_id;
              return (
                <div key={f.finding_id} className="bg-slate-950 border border-slate-800 rounded-xl overflow-hidden shadow-lg">
                  <div
                    onClick={() => setExpandedId(isExpanded ? null : f.finding_id)}
                    className="p-5 flex items-center justify-between cursor-pointer hover:bg-slate-900/50 transition-colors"
                  >
                    <div className="flex items-center gap-4">
                      <span className={`px-2.5 py-1 rounded text-xs font-mono font-semibold uppercase ${
                        f.source === 'detector' ? 'bg-indigo-950 text-indigo-300 border border-indigo-800' : 'bg-amber-950 text-amber-300 border border-amber-800'
                      }`}>
                        {f.source}
                      </span>
                      <div>
                        <h3 className="text-base font-semibold text-slate-100">{f.title}</h3>
                        <p className="text-xs text-slate-400 mt-0.5">{f.explanation}</p>
                      </div>
                    </div>

                    <div className="flex items-center gap-6">
                      <div className="text-right">
                        <span className="text-xs text-slate-500 block">CONFIDENCE {(f.confidence * 100).toFixed(0)}%</span>
                        <span className="text-lg font-mono font-bold text-emerald-400">{formatINR(f.amount_paise)}</span>
                      </div>
                      {isExpanded ? <ChevronUp className="w-5 h-5 text-slate-500" /> : <ChevronDown className="w-5 h-5 text-slate-500" />}
                    </div>
                  </div>

                  {isExpanded && (
                    <div className="border-t border-slate-800 p-5 bg-slate-900/30 space-y-6">
                      {/* Exact SQL Executed */}
                      <div>
                        <span className="text-xs font-mono font-semibold text-indigo-400 block mb-2">PROVING SQL QUERY (DUCKDB EXECUTED)</span>
                        <pre className="bg-slate-950 border border-slate-800 p-4 rounded-lg text-xs font-mono text-slate-300 overflow-x-auto">
                          {f.sql}
                        </pre>
                      </div>

                      {/* Evidence Rows */}
                      <div>
                        <span className="text-xs font-mono font-semibold text-slate-400 block mb-2">PRIMARY KEY EVIDENCE ROWS</span>
                        <div className="overflow-x-auto border border-slate-800 rounded-lg">
                          <table className="w-full text-xs text-left font-mono">
                            <thead className="bg-slate-950 text-slate-400 border-b border-slate-800">
                              <tr>
                                <th className="p-3">Table</th>
                                <th className="p-3">Primary Key</th>
                                <th className="p-3">Key Value</th>
                                <th className="p-3">Extracted Columns</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-800">
                              {f.evidence.map((ev, i) => (
                                <tr key={i} className="hover:bg-slate-900/50">
                                  <td className="p-3 text-indigo-300">{ev.table}</td>
                                  <td className="p-3 text-slate-400">{ev.primary_key}</td>
                                  <td className="p-3 text-emerald-400 font-semibold">{ev.primary_key_value}</td>
                                  <td className="p-3 text-slate-300">{JSON.stringify(ev.columns)}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>

                      {/* Recovery Action Card */}
                      {f.recovery_action && (
                        <div className="bg-slate-950 border border-indigo-900/50 p-4 rounded-lg flex items-center justify-between">
                          <div>
                            <span className="text-xs font-mono text-indigo-400 uppercase tracking-wider block">RECOVERY ACTION</span>
                            <h4 className="text-sm font-bold text-slate-100">{f.recovery_action.title}</h4>
                            <p className="text-xs text-slate-400">{f.recovery_action.description}</p>
                          </div>

                          <div className="flex items-center gap-3">
                            <button
                              onClick={() => handleTriggerRecovery(f.recovery_action.payload)}
                              className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-semibold flex items-center gap-2 transition-colors"
                            >
                              <Play className="w-3.5 h-3.5" /> Execute Recovery Action
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {/* Tab 2: Rejected Hypotheses */}
        {activeTab === 'rejected' && (
          <div className="space-y-4">
            <div className="bg-amber-950/30 border border-amber-800/50 p-4 rounded-xl text-xs text-amber-200">
              <strong>LLM Safety Guard Signal:</strong> The agent generates hypotheses, executes SQL, and explicitly confirms or rejects hypotheses based on evidence rows. Below are candidate hypotheses rejected by the agent to prevent hallucinations.
            </div>

            {rejectedData.map((h, i) => (
              <div key={i} className="bg-slate-950 border border-slate-800 p-5 rounded-xl space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-slate-200 flex items-center gap-2">
                    <AlertTriangle className="w-4 h-4 text-amber-400" /> {h.hypothesis_title}
                  </h3>
                  <span className="text-xs bg-red-950 text-red-400 border border-red-800 px-2 py-0.5 rounded font-mono">REJECTED BY AGENT</span>
                </div>
                <p className="text-xs text-slate-400">{h.reason}</p>
                <pre className="bg-slate-900 border border-slate-800 p-3 rounded text-xs font-mono text-slate-400">{h.sql}</pre>
              </div>
            ))}
          </div>
        )}

        {/* Tab 3: Eval Benchmark */}
        {activeTab === 'eval' && evalData && (
          <div className="space-y-6">
            <div className="grid grid-cols-4 gap-4">
              <div className="bg-slate-950 border border-slate-800 p-5 rounded-xl">
                <span className="text-xs text-slate-400 block font-mono">PRECISION</span>
                <span className="text-2xl font-bold text-indigo-400">{evalData.precision * 100}%</span>
              </div>
              <div className="bg-slate-950 border border-slate-800 p-5 rounded-xl">
                <span className="text-xs text-slate-400 block font-mono">RECALL</span>
                <span className="text-2xl font-bold text-emerald-400">{evalData.recall * 100}%</span>
              </div>
              <div className="bg-slate-950 border border-slate-800 p-5 rounded-xl">
                <span className="text-xs text-slate-400 block font-mono">RUPEE RECALL</span>
                <span className="text-2xl font-bold text-emerald-400">{evalData.rupee_recall * 100}%</span>
              </div>
              <div className="bg-slate-950 border border-slate-800 p-5 rounded-xl">
                <span className="text-xs text-slate-400 block font-mono">FALSE POSITIVES / 100K</span>
                <span className="text-2xl font-bold text-amber-400">{evalData.false_positives_per_100k_rows}</span>
              </div>
            </div>

            <div className="bg-slate-950 border border-slate-800 p-6 rounded-xl space-y-4">
              <h3 className="text-base font-bold text-slate-100">Degradation Benchmark (Noise Injection 30%)</h3>
              <div className="grid grid-cols-3 gap-4 text-xs font-mono">
                <div className="bg-slate-900 p-4 rounded-lg">
                  <span className="text-slate-400 block">DEGRADED PRECISION</span>
                  <span className="text-lg font-bold text-indigo-400">{(evalData.degradation_run.degraded_precision * 100).toFixed(2)}%</span>
                </div>
                <div className="bg-slate-900 p-4 rounded-lg">
                  <span className="text-slate-400 block">DEGRADED RECALL</span>
                  <span className="text-lg font-bold text-emerald-400">{(evalData.degradation_run.degraded_recall * 100).toFixed(2)}%</span>
                </div>
                <div className="bg-slate-900 p-4 rounded-lg">
                  <span className="text-slate-400 block">DEGRADED RUPEE RECALL</span>
                  <span className="text-lg font-bold text-emerald-400">{(evalData.degradation_run.degraded_rupee_recall * 100).toFixed(2)}%</span>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Live Execution Result Modal / Notification */}
        {actionResult && (
          <div className="fixed bottom-6 right-6 max-w-md w-full bg-slate-950 border border-emerald-500 p-5 rounded-xl shadow-2xl space-y-3 z-50">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold text-emerald-400 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4" /> RECOVERY ACTION EXECUTED
              </span>
              <button onClick={() => setActionResult(null)} className="text-xs text-slate-500 hover:text-slate-300">Close</button>
            </div>
            <pre className="bg-slate-900 border border-slate-800 p-3 rounded text-xs font-mono text-slate-200 overflow-x-auto">
              {JSON.stringify(actionResult, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
