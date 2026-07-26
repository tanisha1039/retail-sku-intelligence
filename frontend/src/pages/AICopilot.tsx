import { useState, useRef, useEffect } from 'react';
import axios from 'axios';
import { 
  Send, Sparkles, Database, 
  Terminal, CheckCircle 
} from 'lucide-react';

interface Message {
  id: string;
  sender: 'user' | 'copilot';
  text: string;
  sql?: string;
  tableHeaders?: string[];
  tableData?: Record<string, any>[];
  isError?: boolean;
}

export const AICopilot: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 'welcome',
      sender: 'copilot',
      text: (
        "Welcome to the Retail SKU Intelligence Copilot. I can compile Natural Language queries directly into executable SQL statements and analyze inventory. What would you like to investigate?"
      )
    }
  ]);
  const [inputVal, setInputVal] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const [expandedSqlId, setExpandedSqlId] = useState<string | null>(null);
  
  const chatEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isTyping]);

  const presetQueries = [
    "Show all overstocked SKUs",
    "How much revenue is locked in overstock?",
    "Which products require discounts?",
    "What are the most risky SKUs?",
    "Show dead stock inventory",
    "Why is Electronics inventory high?"
  ];

  const handleSend = async (textToSend: string) => {
    if (!textToSend.trim()) return;

    // Add user message
    const userMsgId = `user-${Date.now()}`;
    const userMsg: Message = {
      id: userMsgId,
      sender: 'user',
      text: textToSend
    };
    
    setMessages(prev => [...prev, userMsg]);
    setInputVal('');
    setIsTyping(true);

    try {
      const res = await axios.post('http://localhost:8000/copilot/chat', {
        question: textToSend
      });

      const copilotMsg: Message = {
        id: `copilot-${Date.now()}`,
        sender: 'copilot',
        text: res.data.explanation,
        sql: res.data.sql_query,
        tableHeaders: res.data.columns,
        tableData: res.data.data
      };

      setMessages(prev => [...prev, copilotMsg]);
    } catch (error: any) {
      console.error('Copilot Chat Error:', error);
      const errMsg: Message = {
        id: `copilot-error-${Date.now()}`,
        sender: 'copilot',
        text: 'Sorry, I encountered an error translating or executing your query. Please confirm your database connection is active.',
        isError: true
      };
      setMessages(prev => [...prev, errMsg]);
    } finally {
      setIsTyping(false);
    }
  };

  const toggleSql = (id: string) => {
    setExpandedSqlId(expandedSqlId === id ? null : id);
  };

  return (
    <div className="flex flex-col h-[750px] glass-panel rounded-2xl overflow-hidden border border-slate-800">
      {/* Copilot Header */}
      <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between bg-slate-800/10">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 bg-indigo-500/20 rounded-xl border border-indigo-500/30 flex items-center justify-center text-indigo-400">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-xs font-bold text-slate-200">AI Inventory Assistant</h2>
            <p className="text-[9px] text-slate-500 font-semibold uppercase">NL-to-SQL Copilot Engine</p>
          </div>
        </div>
        <div className="flex items-center gap-1.5 text-[10px] text-emerald-400 bg-emerald-500/10 px-2.5 py-1 rounded-full font-bold border border-emerald-500/20">
          <Database className="h-3 w-3" />
          Live Connection
        </div>
      </div>

      {/* Chat Thread */}
      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {messages.map((msg) => {
          const isCopilot = msg.sender === 'copilot';
          return (
            <div key={msg.id} className={`flex ${isCopilot ? 'justify-start' : 'justify-end'} animate-fadeIn`}>
              <div className={`max-w-[85%] rounded-2xl p-5 ${
                isCopilot 
                  ? 'bg-slate-800/40 text-slate-200 border border-slate-800' 
                  : 'bg-indigo-600/30 border border-indigo-500/30 text-indigo-100'
              }`}>
                {/* Message Text */}
                <p className="text-xs leading-relaxed whitespace-pre-line">{msg.text}</p>

                {/* Executed SQL Box */}
                {isCopilot && msg.sql && (
                  <div className="mt-4 border-t border-slate-800 pt-3 space-y-2">
                    <button 
                      onClick={() => toggleSql(msg.id)}
                      className="flex items-center gap-2 text-[10px] text-indigo-400 hover:text-indigo-300 font-semibold transition-colors"
                    >
                      <Terminal className="h-3 w-3" />
                      {expandedSqlId === msg.id ? 'Hide Executed SQL' : 'View Executed SQL Query'}
                    </button>
                    
                    {expandedSqlId === msg.id && (
                      <pre className="bg-[#0b0f19] p-3 rounded-lg text-[10px] text-slate-300 font-mono border border-slate-800/80 overflow-x-auto whitespace-pre-wrap">
                        {msg.sql}
                      </pre>
                    )}
                  </div>
                )}

                {/* Resulting Data Table */}
                {isCopilot && msg.tableData && msg.tableData.length > 0 && (
                  <div className="mt-4 border-t border-slate-800 pt-3">
                    <div className="flex items-center gap-1.5 mb-2 text-[10px] text-slate-500 font-bold uppercase">
                      <CheckCircle className="h-3 w-3 text-emerald-400" />
                      Query Results ({msg.tableData.length} rows returned)
                    </div>
                    <div className="overflow-x-auto border border-slate-800 rounded-lg max-h-48 overflow-y-auto">
                      <table className="w-full text-left border-collapse text-[10px]">
                        <thead>
                          <tr className="bg-slate-800/50 text-slate-400 font-semibold uppercase border-b border-slate-800">
                            {msg.tableHeaders?.map((header) => (
                              <th key={header} className="px-3 py-2 font-bold">{header.replace(/_/g, ' ')}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/60 text-slate-300">
                          {msg.tableData.map((row, rIdx) => (
                            <tr key={rIdx} className="hover:bg-slate-800/20">
                              {msg.tableHeaders?.map((header) => (
                                <td key={header} className="px-3 py-2">
                                  {typeof row[header] === 'number' 
                                    ? (header.includes('cost') || header.includes('price') || header.includes('value') || header.includes('revenue') || header.includes('profit') 
                                        ? `$${row[header].toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}` 
                                        : row[header].toLocaleString()) 
                                    : String(row[header])}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {isTyping && (
          <div className="flex justify-start animate-pulse">
            <div className="bg-slate-800/40 border border-slate-800 text-slate-400 text-xs px-4 py-3 rounded-2xl">
              Copilot is compiling query...
            </div>
          </div>
        )}
        <div ref={chatEndRef} />
      </div>

      {/* Preset Query Bubbles */}
      <div className="px-6 py-3 border-t border-slate-800 bg-slate-800/10 flex flex-wrap gap-2">
        {presetQueries.map((q) => (
          <button
            key={q}
            onClick={() => handleSend(q)}
            disabled={isTyping}
            className="text-[10px] bg-slate-800 hover:bg-indigo-600/20 hover:text-indigo-300 hover:border-indigo-500/30 border border-slate-700/50 text-slate-300 px-3 py-1.5 rounded-lg transition-all"
          >
            {q}
          </button>
        ))}
      </div>

      {/* Chat Input Bar */}
      <div className="p-4 border-t border-slate-800 bg-[#0b0f19] flex gap-3">
        <input
          type="text"
          placeholder="Ask Copilot (e.g. 'Show dead stock inventory' or 'How much profit do we expect from markdowns?')..."
          value={inputVal}
          onChange={(e) => setInputVal(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleSend(inputVal)}
          disabled={isTyping}
          className="flex-1 px-4 py-3 text-xs rounded-xl glass-input"
        />
        <button
          onClick={() => handleSend(inputVal)}
          disabled={isTyping || !inputVal.trim()}
          className="px-5 py-3 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-slate-100 font-bold rounded-xl flex items-center justify-center gap-2 transition-all cursor-pointer"
        >
          <Send className="h-4 w-4" />
          <span className="text-xs hidden md:inline">Send Query</span>
        </button>
      </div>
    </div>
  );
};
