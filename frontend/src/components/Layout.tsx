import React, { useState } from 'react';
import { 
  LayoutDashboard, Search, Tag, ShoppingCart, 
  Trash2, MessageSquare, RefreshCw, Layers
} from 'lucide-react';
import axios from 'axios';

interface LayoutProps {
  children: React.ReactNode;
  activeTab: string;
  setActiveTab: (tab: string) => void;
}

export const Layout: React.FC<LayoutProps> = ({ children, activeTab, setActiveTab }) => {
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [refreshMessage, setRefreshMessage] = useState('');

  const handleRefresh = async () => {
    setIsRefreshing(true);
    setRefreshMessage('Running ML pipelines...');
    try {
      await axios.post('http://localhost:8000/ml/trigger');
      setRefreshMessage('Pipeline triggered! Re-fetching in 5s...');
      setTimeout(() => {
        setIsRefreshing(false);
        setRefreshMessage('');
        window.location.reload();
      }, 5000);
    } catch (error) {
      console.error('Error triggering pipeline:', error);
      setRefreshMessage('Failed to trigger pipeline.');
      setTimeout(() => {
        setIsRefreshing(false);
        setRefreshMessage('');
      }, 3000);
    }
  };

  const navItems = [
    { id: 'dashboard', name: 'Dashboard', icon: LayoutDashboard },
    { id: 'sku', name: 'SKU Intelligence', icon: Search },
    { id: 'markdown', name: 'Markdown Optimization', icon: Tag },
    { id: 'reorder', name: 'Reorder Recommendations', icon: ShoppingCart },
    { id: 'deadstock', name: 'Dead Stock', icon: Trash2 },
    { id: 'copilot', name: 'AI Copilot', icon: MessageSquare },
  ];

  return (
    <div className="flex h-screen bg-[#070b19] text-slate-100 overflow-hidden">
      {/* Sidebar */}
      <aside className="w-64 glass-panel border-r border-slate-800 flex flex-col justify-between shrink-0">
        <div>
          {/* Logo / Header */}
          <div className="h-16 flex items-center px-6 border-b border-slate-800 gap-3">
            <Layers className="h-6 w-6 text-indigo-400" />
            <span className="font-bold text-lg tracking-wider bg-gradient-to-r from-indigo-400 to-cyan-400 bg-clip-text text-transparent">
              SKU Intelligence
            </span>
          </div>

          {/* Navigation Links */}
          <nav className="p-4 space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`w-full flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium transition-all duration-200 ${
                    isActive 
                      ? 'bg-indigo-600/30 border-l-4 border-indigo-500 text-indigo-300' 
                      : 'text-slate-400 hover:bg-slate-800/40 hover:text-slate-200'
                  }`}
                >
                  <Icon className="h-5 w-5" />
                  {item.name}
                </button>
              );
            })}
          </nav>
        </div>

        {/* User Footer */}
        <div className="p-4 border-t border-slate-800">
          <div className="flex items-center gap-3 px-2">
            <div className="h-9 w-9 rounded-full bg-indigo-500/20 border border-indigo-400/40 flex items-center justify-center font-bold text-indigo-300 text-sm">
              JD
            </div>
            <div className="overflow-hidden">
              <p className="text-xs font-semibold truncate">Jane Doe</p>
              <p className="text-[10px] text-slate-500 truncate">Inventory Manager</p>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        {/* Top Navbar */}
        <header className="h-16 border-b border-slate-800 glass-panel flex items-center justify-between px-8 shrink-0">
          <div>
            <h1 className="text-base font-semibold text-slate-200 capitalize">
              {activeTab === 'sku' ? 'SKU Intelligence Profile' : `${activeTab} Management`}
            </h1>
          </div>

          <div className="flex items-center gap-4">
            {refreshMessage && (
              <span className="text-xs text-indigo-400 font-medium animate-pulse">
                {refreshMessage}
              </span>
            )}
            <button
              onClick={handleRefresh}
              disabled={isRefreshing}
              className={`flex items-center gap-2 px-3 py-1.5 bg-indigo-600/20 hover:bg-indigo-600/30 border border-indigo-500/30 text-indigo-300 text-xs font-semibold rounded-lg transition-all ${
                isRefreshing ? 'opacity-50 cursor-not-allowed' : ''
              }`}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
              Refresh Analytics Engine
            </button>
          </div>
        </header>

        {/* Page Container */}
        <main className="flex-1 overflow-y-auto p-8 relative">
          {children}
        </main>
      </div>
    </div>
  );
};
